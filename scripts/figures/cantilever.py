# SPDX-FileContributor: Christophe Prud'homme <christophe.prudhomme@feelpp.org>
#
# SPDX-FileCopyrightText: 2026 University of Strasbourg
#
# SPDX-License-Identifier: GPL-3.0-only
# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["vtk==9.4.2", "numpy==2.2.6", "matplotlib==3.10.3", "pillow==13.0.0"]
# ///

"""Render a side view of the Solid beam once, then check it offline in Antora CI."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

SCRIPT = Path(__file__).resolve()
RECIPE = SCRIPT.with_suffix(".json")
ROOT = SCRIPT.parents[2]


def digest(content: bytes) -> str:
    """Return a SHA-256 digest suitable for the reference manifest."""
    return hashlib.sha256(content).hexdigest()


def fingerprint(recipe: dict, png: bytes) -> dict:
    """Bind the PNG to the inputs and renderer without importing the plotting stack."""
    return {
        "recipe_sha256": digest(json.dumps(recipe, sort_keys=True).encode()),
        "script_sha256": digest(SCRIPT.read_bytes()),
        "png_sha256": digest(png),
    }


def download(file_id: str | None, archive: Path) -> None:
    """Fetch one public Girder file only for a requested refresh."""
    if not file_id or not re.fullmatch(r"[a-f0-9]{24}", file_id):
        raise ValueError("No published Girder file ID. Use --archive with the verified ZIP.")
    url = f"https://girder.math.unistra.fr/api/v1/file/{file_id}/download"
    with urlopen(url, timeout=60) as response:
        archive.write_bytes(response.read())


def read_case(archive: Path, folder: Path, recipe: dict):
    """Read the pinned EnSight surface data and the full volume fields."""
    if digest(archive.read_bytes()) != recipe["sha256"]:
        raise ValueError("Archive SHA-256 does not match the reviewed dataset.")
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from vtkmodules.vtkCommonDataModel import VTK_TETRA
    from vtkmodules.vtkIOEnSight import vtkGenericEnSightReader

    with ZipFile(archive) as source:
        for entry in source.namelist():
            if re.fullmatch(r"solid\.exports/Export\.[\w.-]+", entry):
                source.extract(entry, folder)

    reader = vtkGenericEnSightReader()
    reader.SetCaseFileName(str((folder / recipe["case_file"]).resolve(strict=True)))
    reader.ReadAllVariablesOn()
    reader.Update()
    result = reader.GetOutput()
    if result.GetNumberOfBlocks() != 1:
        raise ValueError("Expected one solid block.")
    mesh = result.GetBlock(0)
    if not mesh.IsHomogeneous() or mesh.GetCellType(0) != VTK_TETRA:
        raise ValueError("Expected P1 tetrahedra.")

    def array(field):
        if field is None:
            raise ValueError("Missing EnSight data array.")
        return vtk_to_numpy(field).copy()

    return (
        array(mesh.GetPoints().GetData()).astype(float),
        array(mesh.GetCells().GetConnectivityArray()).reshape(-1, 4),
        array(mesh.GetPointData().GetArray("solid.displacement")).astype(float),
        array(mesh.GetCellData().GetArray("solid.von_mises_criterion")).astype(float),
    )


def boundary(tetra, mask):
    """Select the surface triangles and their parent cells on one boundary plane."""
    cells = mask[tetra].sum(axis=1) == 3
    selected = tetra[cells]
    if not len(selected):
        raise ValueError("No triangular faces on the requested boundary.")
    return selected[mask[selected]].reshape(-1, 3), cells


def render(data, recipe: dict, target: Path) -> None:
    """Plot nodal displacement in mm and elemental von Mises stress in MPa at z=0."""
    import matplotlib
    import numpy as np

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    xyz, tetra, u, vm = data
    ref = recipe["values"]
    if (len(xyz), len(tetra)) != (ref["nodes"], ref["tetrahedra"]):
        raise ValueError("Unexpected mesh size.")
    if not all(np.isfinite(a).all() for a in (xyz, u, vm)) or vm.min() < 0:
        raise ValueError("Invalid coordinates, displacement or stress.")
    if recipe["view"]["plane"] != "z=0":
        raise ValueError("This renderer requires the z=0 face.")
    np.testing.assert_allclose(xyz.min(0), [0, -0.05, 0], atol=1e-8)
    np.testing.assert_allclose(xyz.max(0), [1, 0.05, 0.2], atol=1e-8)
    np.testing.assert_allclose(u[xyz[:, 0] == 0], 0, atol=1e-12)

    # Integrate the linear displacement on the entire loaded end, not just its edge.
    tip, _ = boundary(tetra, xyz[:, 0] == 1)
    edges = xyz[tip[:, 1:]] - xyz[tip[:, :1]]
    areas = np.linalg.norm(np.cross(edges[:, 0], edges[:, 1]), axis=1) / 2
    np.testing.assert_allclose(areas.sum(), 0.02, rtol=1e-6)
    mean = np.average(u[tip, 1].mean(axis=1), weights=areas)
    np.testing.assert_allclose(mean, ref["tip_mean_y_m"], rtol=1e-6)
    np.testing.assert_allclose(vm.max(), ref["von_mises_max_Pa"], rtol=1e-6)

    triangles, parents = boundary(tetra, xyz[:, 2] == 0)
    factor = recipe["view"]["deformation_scale"]
    p = xyz + factor * u
    vertical, stress = u[:, 1] * 1e3, vm * 1e-6
    if vertical.min() < -0.95 or vertical.max() > 0.001 or stress.max() > 32:
        raise ValueError("Review the color limits for these results.")

    ink, muted = "#123944", "#42606b"
    with plt.rc_context({"font.family": "DejaVu Sans", "text.color": ink}):
        fig = plt.figure(figsize=(12, 7.1), facecolor="white")
        fig.text(0.046, 0.929, "Cantilever beam under an end load", fontsize=21, weight="bold")
        fig.text(
            0.954,
            0.934,
            "Feel++ Solid   /   " + recipe["feelpp"],
            ha="right",
            fontsize=12,
            color="#00685e",
            weight="bold",
        )
        fig.text(
            0.047,
            0.873,
            f"3D model   ·   Side view at z = 0   ·   10 kN downward load"
            f"   ·   Deformation scaled by {factor}×",
            fontsize=12,
            color=muted,
        )
        for i, (y, label, value, ticks) in enumerate(
            [
                (
                    0.532,
                    "Vertical displacement (mm)",
                    f"Mean at free end   {mean * 1e3:.4f} mm",
                    [-0.9, -0.6, -0.3, 0],
                ),
                (
                    0.137,
                    "von Mises stress (MPa)",
                    f"Peak stress   {stress.max():.2f} MPa",
                    [0, 8, 16, 24, 32],
                ),
            ]
        ):
            fig.text(0.047, y + 0.27, label, fontsize=14, weight="bold")
            fig.text(0.828, y + 0.27, value, fontsize=12, ha="right", color=muted)
            ax = fig.add_axes([0.047, y, 0.781, 0.246])
            if i == 0:
                field = ax.tripcolor(
                    p[:, 0],
                    p[:, 1],
                    triangles,
                    vertical,
                    shading="gouraud",
                    cmap="viridis",
                    vmin=-0.95,
                    vmax=0.001,
                )
            else:
                field = ax.tripcolor(
                    p[:, 0],
                    p[:, 1],
                    triangles,
                    facecolors=stress[parents],
                    cmap="inferno",
                    vmin=0,
                    vmax=32,
                )
            ax.plot(
                [0, 1, 1, 0, 0],
                [0.05, 0.05, -0.05, -0.05, 0.05],
                lw=1,
                color="#708791",
                ls=(0, (4, 4)),
            )
            ax.plot([0, 0], [-0.06, 0.06], color=ink, lw=2)
            for h in np.arange(-0.055, 0.061, 0.014):
                ax.plot([-0.009, 0], [h - 0.008, h], color=ink, lw=0.85)
            ax.set(xlim=(-0.011, 1.008), ylim=(-0.126, 0.063), aspect="equal")
            ax.set_yticks([])
            ax.spines[:].set_visible(False)
            ax.set_xticks([])
            if i:
                ax.set_xticks(np.arange(6) / 5)
                ax.tick_params(length=3, labelsize=10, colors=muted)
                ax.set_xlabel("Position along the beam (m)", color=muted, fontsize=11)
            legend = fig.add_axes([0.861, y + 0.021, 0.014, 0.197])
            bar = fig.colorbar(field, cax=legend, ticks=ticks)
            bar.outline.set_visible(False)
            bar.ax.tick_params(labelsize=10, width=0.65, length=3, colors=muted)
        fig.text(
            0.047,
            0.017,
            "Dashed lines show the unloaded beam. Colors show the computed values.",
            fontsize=11,
            color=muted,
        )
        fig.savefig(target, dpi=150, metadata={"Software": "Feel++ Solid"})
        plt.close(fig)


def main() -> None:
    """Check the committed image offline or regenerate it from a pinned reference."""
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--check", action="store_true", help="check the PNG offline")
    source.add_argument("--archive", type=Path, help="local reference ZIP")
    source.add_argument("--girder", action="store_true", help="use the public file ID")
    args = parser.parse_args()
    recipe = json.loads(RECIPE.read_text(encoding="utf-8"))
    locked = recipe.pop("render", None)
    png = ROOT / recipe["image"]
    if args.check:
        if not png.is_file() or locked != fingerprint(recipe, png.read_bytes()):
            parser.error("Stale or missing cantilever figure. Regenerate from the pinned ZIP.")
        print("Verified cantilever figure, data recipe and renderer.")
        return

    with TemporaryDirectory() as name:
        work = Path(name)
        archive = args.archive or work / "data.zip"
        if args.girder:
            download(recipe["girder_file_id"], archive)
        data = read_case(archive, work, recipe)
        rendered = work / "view.png"
        render(data, recipe, rendered)
        image = rendered.read_bytes()
    recipe["render"] = fingerprint(recipe, image)
    png.parent.mkdir(parents=True, exist_ok=True)
    png.write_bytes(image)
    RECIPE.write_text(json.dumps(recipe, indent=2) + "\n", encoding="utf-8")
    print(recipe["image"], recipe["render"]["png_sha256"])


if __name__ == "__main__":
    main()
