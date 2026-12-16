# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Recompute the two archived P1 fields' statistics offline with Python 3.10+."""

import argparse
import csv
import hashlib
import json
import math
import struct
import sys
from pathlib import Path
from zipfile import ZipFile

# Pin the public r01 recipes. Each recipe pins its EnSight ZIP and VTK.js scene.
RECIPES = {
    "bratu": "53390692cd955ac5bf8ef518918633e1de05fdf4b75ec6d3aa3ea77caca222bd",
    "advection-skew": "33e48999c1b8c45c43b896d88ddd0a7e9759594cf8ee231cd4c7c94bb843f85c",
}
TOL = 1e-6  # About eight Float32 spacings at unit magnitude.
FIELD = "cfpdes.equation1.solution"


def check_digest(payload: bytes, digest: str, name: str) -> None:
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch for {name}")


def check_boundary(case: str, points: list[tuple], values: tuple) -> tuple[int, float]:
    """Compare the exported boundary nodes to the prescribed unit-square data."""
    errors = []
    for (x, y, z), u in zip(points, values, strict=True):
        if not (0 <= x <= 1 and 0 <= y <= 1 and z == 0 and math.isfinite(u)):
            raise ValueError("Invalid unit-square sample")
        if x in (0, 1) or y in (0, 1):
            # The two corner point markers with conflicting edge data are zero.
            one = case == "advection-skew" and (x == 0 or y == 1) and x != 1 and y != 0
            errors.append(abs(u - int(one)))
    if not errors or max(errors) > TOL:
        raise ValueError("Dirichlet data mismatch")
    return len(errors), max(errors)


def read_field(directory: Path, case: str) -> tuple[list[tuple], tuple, tuple]:
    """Read the specific one-part EnSight Gold exports and compare scene nodes."""
    stem = f"cfpdes-{case}"
    folder = directory if (directory / f"{stem}.json").exists() else directory / stem
    recipe = folder / f"{stem}.json"
    check_digest(recipe.read_bytes(), RECIPES[case], recipe.name)
    meta = json.loads(recipe.read_bytes())
    archive, scene = folder / meta["archive"], folder / meta["scene"]
    check_digest(archive.read_bytes(), meta["sha256"], archive.name)
    check_digest(scene.read_bytes(), meta["scene_sha256"], scene.name)
    with ZipFile(archive) as results:
        for name, digest in meta["inputs"].items():
            check_digest(results.read(name), digest, name)
        geometry = results.read("cfpdes.exports/Export.geo")
        scalar = results.read(f"cfpdes.exports/Export.{FIELD}.scl.0001")
    # Gold binary, little-endian, automatic IDs, one part, 80-byte text records.
    offset = geometry.index(b"coordinates") + 80
    n = struct.unpack_from("<I", geometry, offset)[0]
    xyz = struct.unpack_from(f"<{3 * n}f", geometry, offset + 4)
    points = list(zip(xyz[:n], xyz[n : 2 * n], xyz[2 * n :], strict=True))
    values = struct.unpack(f"<{n}f", scalar[scalar.index(b"coordinates") + 80 :])
    cells = geometry.index(b"tria3") + 80
    count = struct.unpack_from("<I", geometry, cells)[0]
    triangles = struct.unpack(f"<{3 * count}I", geometry[cells + 4 :])

    with ZipFile(scene) as view:
        data = json.loads(view.read("surface/index.json"))

        def floats(array: dict) -> tuple:
            ref = array["ref"]
            raw = view.read(f"surface/{ref['basepath']}/{ref['id']}")
            return struct.unpack(f"<{array['size']}f", raw)

        (field,) = [
            a["data"]
            for a in data["pointData"]["arrays"]
            if a["data"]["name"] == "Solution"
        ]
        vtk_xyz = floats(data["points"])
        vtk_points = list(zip(vtk_xyz[::3], vtk_xyz[1::3], vtk_xyz[2::3], strict=True))
        if floats(field) != values or vtk_points != points:
            raise ValueError("Scene and EnSight samples differ")
    return points, values, triangles


def summarize(case: str, folder: Path) -> dict:
    """Integrate the linear interpolant over triangles and locate nodal extrema."""
    points, u, triangles = read_field(folder, case)
    n_boundary, error = check_boundary(case, points, u)
    areas, integrals = [], []
    for start in range(0, len(triangles), 3):
        i, j, k = (v - 1 for v in triangles[start : start + 3])
        (x, y, _), (a, b, _), (c, d, _) = points[i], points[j], points[k]
        area = abs((a - x) * (d - y) - (b - y) * (c - x)) / 2
        areas.append(area)
        integrals.append(area * (u[i] + u[j] + u[k]) / 3)
    area = math.fsum(areas)
    if min(areas) <= 0 or abs(area - 1) > TOL:
        raise ValueError("Inconsistent unit-square mesh")
    peak = points[u.index(max(u))]
    return {
        "case": case,
        "nodes": len(points),
        "triangles": len(areas),
        "minimum": f"{min(u):.9g}",
        "maximum": f"{max(u):.9g}",
        "peak_x": f"{peak[0]:.9g}",
        "peak_y": f"{peak[1]:.9g}",
        "area_mean": f"{math.fsum(integrals) / area:.9g}",
        "boundary_nodes": n_boundary,
        "max_boundary_error": f"{error:.6g}",
        "below_minus_1e_6": sum(v < -TOL for v in u),
        "above_1_plus_1e_6": sum(v > 1 + TOL for v in u),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="Folder containing both ZIP, JSON and VTK.js sets"
    )
    directory = parser.parse_args().directory
    rows = [summarize(case, directory) for case in RECIPES]
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
