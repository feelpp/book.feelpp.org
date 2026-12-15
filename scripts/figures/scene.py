# SPDX-FileContributor: Christophe Prud'homme <christophe.prudhomme@feelpp.org>
#
# SPDX-FileCopyrightText: 2026 University of Strasbourg
#
# SPDX-License-Identifier: GPL-3.0-only

"""Convert a trusted, single-rank EnSight Gold export to a VTK.js surface scene."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

RECIPES = Path(__file__).with_name("scenes.json")


def read_mesh(case: Path, expected_time: float):
    """Load every material at the requested exported time, refusing truncated runs."""
    from vtkmodules.vtkIOEnSight import vtkGenericEnSightReader

    reader = vtkGenericEnSightReader()
    reader.SetCaseFileName(str(case.resolve(strict=True)))
    reader.ReadAllVariablesOn()
    reader.UpdateInformation()
    times = reader.GetTimeSets()
    if not times or times.GetNumberOfItems() != 1:
        raise ValueError("Expected one EnSight time set")
    end = times.GetItem(0).GetRange()[1]
    if not math.isclose(end, expected_time, rel_tol=1e-6, abs_tol=1e-8):
        raise ValueError(f"Last output is at {end}, expected {expected_time}")
    reader.SetTimeValue(end)
    reader.Update()
    blocks = reader.GetOutput()
    if not blocks.GetNumberOfBlocks():
        raise ValueError("Empty EnSight output")
    return [blocks.GetBlock(i) for i in range(blocks.GetNumberOfBlocks())]


def surface(block, recipe: dict):
    """Extract boundary triangles, preserving point and cell associations."""
    from vtkmodules.vtkFiltersCore import vtkTriangleFilter
    from vtkmodules.vtkFiltersGeometry import vtkDataSetSurfaceFilter

    skin = vtkDataSetSurfaceFilter()
    skin.SetInputData(block)
    triangles = vtkTriangleFilter()
    triangles.PassVertsOff()
    triangles.PassLinesOff()
    triangles.SetInputConnection(skin.GetOutputPort())
    triangles.Update()
    mesh = triangles.GetOutput()
    if not mesh.GetNumberOfPolys():
        raise ValueError("No surface triangles")
    fields = {"point": mesh.GetPointData(), "cell": mesh.GetCellData()}
    keep = set()
    for field in recipe["fields"]:
        association = field["association"]
        source = fields[association].GetArray(field["source"])
        if source is None:
            raise ValueError(f"Missing {association} field {field['source']}")
        add_scalar(fields[association], source, field)
        keep.add(field["name"])
    if "warp" in recipe:
        vector = recipe["warp"]["source"]
        displacement = fields["point"].GetArray(vector)
        if displacement is None or displacement.GetNumberOfComponents() != 3:
            raise ValueError("Deformation needs three components per point")
        keep.add(vector)
    for arrays in fields.values():
        for i in reversed(range(arrays.GetNumberOfArrays())):
            if arrays.GetArrayName(i) not in keep:
                arrays.RemoveArray(i)
    return mesh


def add_scalar(arrays, source, field: dict) -> None:
    """Select a component or vector norm and convert it to the displayed unit."""
    import numpy as np
    from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy

    data = vtk_to_numpy(source)
    if data.ndim == 2:
        component = field["component"]
        data = np.linalg.norm(data, axis=1) if component == "norm" else data[:, component]
    values = np.asarray(data * field.get("scale", 1), dtype=np.float32)
    if not np.isfinite(values).all():
        raise ValueError(f"Nonfinite values in {field['source']}")
    scalar = numpy_to_vtk(values, deep=True)
    scalar.SetName(field["name"])
    arrays.AddArray(scalar)


def export(blocks: list, recipe: dict, folder: Path) -> dict:
    """Write a standard vtkHttpDataSetReader scene with a parallel camera."""
    from vtkmodules.vtkFiltersCore import vtkAppendPolyData
    from vtkmodules.vtkIOExport import vtkJSONDataSetWriter

    append = vtkAppendPolyData()
    for block in blocks:
        append.AddInputData(surface(block, recipe))
    append.Update()
    mesh = append.GetOutput()
    writer = vtkJSONDataSetWriter()
    writer.GetArchiver().SetArchiveName(str(folder / "surface"))
    writer.SetInputData(mesh)
    writer.Write()
    center = mesh.GetCenter()
    length = mesh.GetLength()
    first = recipe["fields"][0]
    mapper = {
        "colorByArrayName": first["name"],
        "colorMode": 1,
        "scalarMode": 3 if first["association"] == "point" else 4,
    }
    scene = {
        "version": 1.0,
        "background": [0.97, 0.98, 1],
        "camera": {
            "focalPoint": center,
            "position": [center[0], center[1], center[2] + 2 * length],
            "viewUp": [0, 1, 0],
        },
        "centerOfRotation": center,
        "scene": [
            {
                "name": recipe["title"],
                "type": "vtkHttpDataSetReader",
                "vtkHttpDataSetReader": {"url": "surface"},
                "mapper": mapper,
                "property": {"representation": 2, "opacity": 1},
            }
        ],
        "lookupTables": {},
        "feelpp": recipe,
    }
    (folder / "index.json").write_text(json.dumps(scene, allow_nan=False, sort_keys=True))
    return {"points": mesh.GetNumberOfPoints(), "triangles": mesh.GetNumberOfPolys()}


def build(case: Path, recipe: dict, output: Path) -> dict:
    """Archive only the public surface. Use stable ordering and timestamps."""
    blocks = read_mesh(case, recipe.get("time", 0))
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        stats = export(blocks, recipe, folder)
        if not (folder / "surface/index.json").is_file():
            raise ValueError("VTK did not write the dataset")
        with ZipFile(output, "x") as archive:
            for file in sorted(folder.rglob("*")):
                if file.is_file():
                    info = ZipInfo(file.relative_to(folder).as_posix())
                    archive.writestr(info, file.read_bytes(), compress_type=ZIP_DEFLATED)
    return {**stats, "sha256": hashlib.sha256(output.read_bytes()).hexdigest()}


def main() -> None:
    """Build one scene outside the ordinary Antora build."""
    recipes = json.loads(RECIPES.read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", choices=recipes)
    parser.add_argument("case", type=Path, help="Path to Export.case")
    parser.add_argument("output", type=Path, help="New .vtkjs file")
    args = parser.parse_args()
    print(json.dumps(build(args.case, recipes[args.example], args.output)))


if __name__ == "__main__":
    main()
