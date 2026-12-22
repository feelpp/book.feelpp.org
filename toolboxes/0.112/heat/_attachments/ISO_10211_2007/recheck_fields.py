# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only

"""Reintegrate a trusted local Heat archive with feelpp-results, NumPy and Gmsh.

Read Gmsh 4.1 coordinates and markers, then match the P1 temperature at each
vertex of the EnSight output. Run once for each mesh. The output shows both
trace fluxes independently of the CSV postprocessor.
"""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import gmsh
import numpy as np
from feelpp.results import open_case, write_csv

# Film coefficient, ambient temperature. Sign follows the reported flux direction.
WALLS = {
    2: {"bottom": (1 / 0.11, 20), "top": (1 / 0.06, 0)},
    3: {"alpha": (5, 20), "beta": (5, 15), "gamma": (20, 0)},
    4: {"Interior_wall": (10, 1), "Exterior_wall": (10, 0)},
}
K = {
    2: {"mat1": 1.15, "mat2": 0.12, "mat3": 0.029, "mat4": 230.0},
    3: {
        "Internal_wall_lower": 0.7,
        "Internal_wall_upper": 0.7,
        "External_wall": 1.0,
        "Floor": 1.0,
        "Insulation": 0.04,
        "Horizontal_structure": 2.5,
    },
    4: {"Iron_bar": 50.0, "Insulation_layer": 0.1},
}


def read_mesh(source):
    """Read the linear simplex cells on each physical entity."""
    gmsh.initialize([], readConfigFiles=False)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.open(str(source))
        tags, points, _ = gmsh.model.mesh.getNodes()
        if not np.array_equal(np.sort(tags), np.arange(1, len(tags) + 1)):
            raise ValueError("Expected consecutive Gmsh node IDs")
        points = points.reshape(-1, 3)[tags.argsort()]
        groups = {}
        for dim, marker in gmsh.model.getPhysicalGroups():
            name = gmsh.model.getPhysicalName(dim, marker)
            blocks = []
            for entity in gmsh.model.getEntitiesForPhysicalGroup(dim, marker):
                kinds, _, nodes = gmsh.model.mesh.getElements(dim, entity)
                if kinds.tolist() != [{1: 1, 2: 2, 3: 4}[dim]]:
                    raise ValueError(f"Expected linear simplices on {name}")
                blocks.append(nodes[0].reshape(-1, dim + 1).astype(int) - 1)
            groups[name] = np.concatenate(blocks)
        return points, groups
    finally:
        gmsh.finalize()


def read_temperature(archive, points, groups):
    """Map all material parts to one mesh. Check continuity at shared vertices."""
    keys = {tuple(p): i for i, p in enumerate(points.astype("f4"))}
    if len(keys) != len(points):
        raise ValueError("Ambiguous EnSight coordinates")
    values = np.full(len(points), np.nan)
    with open_case(archive) as case:
        if case.times != (0.0,):
            raise ValueError("Expected one steady state")
        for block in case.read("heat.temperature", 0):
            indices = [keys[p] for p in zip(*block.mesh.coordinates, strict=True)]
            trace = np.asarray(block.components[0])
            old = values[indices]
            if np.any(np.isfinite(old) & (old != trace)):
                raise ValueError("Discontinuous temperature on a contact")
            values[indices] = trace
    # Gmsh can retain nodes unused by any element after mesh optimisation.
    for marker, cells in groups.items():
        if not np.isfinite(values[cells]).all():
            raise ValueError(f"Missing or nonfinite temperature in {marker}")
    return values


def wall_cells(case, faces, groups, count):
    """Locate the unique adjacent simplex for each external face."""
    owners = {}
    indices = {tuple(sorted(face)): i for i, face in enumerate(faces)}
    dimension = faces.shape[1]
    on_wall = np.zeros(count, dtype=bool)
    on_wall[faces] = True
    for name, conductivity in K[case].items():
        cells = groups[name]
        for cell in cells[on_wall[cells].sum(axis=1) >= dimension]:
            for skip, vertex in enumerate(cell):
                key = tuple(sorted((*cell[:skip], *cell[skip + 1 :])))
                if key in indices:
                    if indices[key] in owners:
                        raise ValueError("A film must belong to only one simplex")
                    owners[indices[key]] = (vertex, conductivity)
    if len(owners) != len(faces):
        raise ValueError("A boundary face has no adjacent simplex")
    return np.array([owners[i] for i in range(len(faces))]).T


def integrate(case, points, groups, values):
    """Use face-mean P1 traces and the signed elemental normal derivative."""
    for wall, (h, ambient) in WALLS[case].items():
        faces = groups[wall]
        dim = faces.shape[1]
        ids, k = wall_cells(case, faces, groups, len(points))
        cells = np.column_stack((faces, ids.astype(int)))
        edges = np.diff(points[cells, :dim], axis=1)
        rhs = np.diff(values[cells], axis=1)
        gradient = np.linalg.solve(edges, rhs[..., None])[..., 0]
        if dim == 2:
            area = edges[:, 0, [1, 0]] * [1, -1]
        else:
            area = np.cross(edges[:, 0], edges[:, 1]) / 2
        # The outward normal points away from the opposite simplex vertex.
        area[(area * edges[:, -1]).sum(axis=1) > 0] *= -1
        length = np.linalg.norm(area, axis=1)
        trace = values[faces]
        sign = -1 if case == 4 else 1
        # Bound sensitivity to rounding the nodal temperatures to float32.
        # Each local derivative is linear in differences between consecutive nodes.
        weights = np.linalg.solve(edges.transpose(0, 2, 1), area[..., None])[..., 0]
        coefficients = -k[:, None] * np.diff(weights, axis=1, prepend=0, append=0)
        global_weights = np.bincount(cells.ravel(), weights=coefficients.ravel())
        active = np.flatnonzero(global_weights)
        half_ulp = np.abs(np.spacing(values[active].astype("f4"))) / 2
        yield {
            "surface": wall,
            "extent": length.sum(),
            "min_C": trace.min(),
            "max_C": trace.max(),
            "gradient": sign * np.sum(k * (area * gradient).sum(axis=1)),
            "gradient_rounding_bound": abs(global_weights[active]) @ half_ulp,
            "film": sign * h * (length @ (ambient - trace.mean(axis=1))),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=int, choices=sorted(WALLS))
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as work, ZipFile(args.archive) as source:
        mesh = Path(work) / "heat.mesh.msh"
        raw = source.read(mesh.name)
        if not raw.startswith(b"$MeshFormat\n4.1 0 8\n"):
            parser.error("Expected an ASCII Gmsh 4.1 mesh")
        mesh.write_bytes(raw)
        points, groups = read_mesh(mesh)
    values = read_temperature(args.archive, points, groups)
    rows = integrate(args.case, points, groups, values)
    write_csv(args.output, rows, lineterminator="\n")


if __name__ == "__main__":
    main()
