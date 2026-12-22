# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Read a cell archive, check each P1 field and derive the meridional viewer data."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import meshio
import numpy as np
from feelpp.results import open_case
from radial import M0, A, B, D, H, Radial, write_csv
from scipy.spatial import cKDTree
from thermal_history import export

SIX_SECTORS_PMOL = 6e-6


def check(ok, message):
    if not ok:
        raise ValueError(message)


def integrate(xyz, elements):
    """Return measures and P1 quadrature weights for the marked simplices."""
    p = xyz[elements]
    u = p[:, 1:] - p[:, :1]
    if elements.shape[1] == 3:
        measure = np.linalg.norm(np.cross(u[:, 0], u[:, 1]), axis=1) / 2
    else:
        measure = np.abs(np.linalg.det(u)) / 6
    m = elements.shape[1]
    check(np.all(measure > 0), "Degenerate elements")
    return measure, np.bincount(
        elements.ravel(), weights=np.repeat(measure / m, m), minlength=len(xyz)
    )


def canonical(ids):
    faces = np.sort(ids, axis=1)
    return faces[np.lexsort(faces.T[::-1])]


def read_fields(archive, times, points, tets):
    """The EnSight node order differs from Gmsh. Check the entire connectivity."""
    with open_case(archive) as case:
        np.testing.assert_allclose(case.times, times, rtol=0, atol=1e-16)
        out = np.empty((len(times), len(points)))
        for i in range(len(times)):
            (block,) = case.read("heat.temperature", i)
            check(
                block.association == "node" and block.mesh.element == "tetra4", "Expected nodal P1"
            )
            if i == 0:
                d, node = cKDTree(points).query(np.asarray(block.mesh.coordinates).T)
                check(
                    np.max(d) < 6e-6 and np.array_equal(np.sort(node), np.arange(len(points))),
                    "Node mismatch",
                )
                np.testing.assert_array_equal(
                    canonical(node[np.asarray(block.mesh.cells)]), canonical(tets)
                )
            out[i, node] = block.components[0]
    check(np.all(np.isfinite(out)) and np.all(out[0] == 100), "Bad field values")
    return out


def gradient_rate(xyz, tets, inner, values):
    """Recover outward normal flux on each membrane facet from its adjacent tetrahedron."""
    side = np.isin(tets, inner)
    owner = tets[side.sum(axis=1) == 3]
    face = owner[np.isin(owner, inner)].reshape(-1, 3)
    np.testing.assert_array_equal(canonical(face), canonical(inner))
    p = xyz[face]
    d = p[:, 1:] - p[:, :1]
    normals = np.cross(d[:, 0], d[:, 1]) / 2
    normals[np.sum(p[:, 0] * normals, axis=1) > 0] *= -1
    matrix = xyz[owner[:, 1:]] - xyz[owner[:, :1]]
    # The normal points from the fluid into the cavity. Its length is the face area.
    coeff = np.linalg.solve(matrix.transpose(0, 2, 1), normals[:, :, None])[:, :, 0]
    diff = values[:, owner[:, 1:]] - values[:, owner[:, :1]]
    return -D * SIX_SECTORS_PMOL * np.einsum("ijk,jk->i", diff, coeff)


def meridian(points, tets, radius, values, error, times):
    """Unroll actual z=0 mesh faces within 1.02 µm of the membrane."""
    subset = np.flatnonzero((np.abs(points[:, 2]) < 1e-6) & (radius < A + 1.02))
    nr = len(np.unique(np.round(radius[subset], 7))) - 1
    n = len(subset) // (nr + 1) - 1
    sect = np.full(len(points), -1)
    sect[subset] = np.arange(len(subset))
    ids = sect[tets]
    ids = ids[(ids >= 0).sum(axis=1) == 3]
    face, counts = np.unique(np.sort(ids[ids >= 0].reshape(-1, 3)), axis=0, return_counts=True)
    check(np.all(counts == 2) and len(face) == 2 * n * nr, "Incomplete central section")
    x, y = points[subset, :2].T
    # Plot distance in micrometres, angle in radians. Domain is explicitly unwrapped.
    xyz = np.column_stack((radius[subset] - A, np.arctan2(y, x), np.zeros_like(x)))
    p = xyz[face]
    flip = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])[:, 2] < 0
    face[flip] = face[flip, ::-1]
    _, w = integrate(points[subset], face)
    data = np.stack([values[:, subset], error[:, subset]], axis=1).astype("<f4")
    meta = {
        "nodes": len(x),
        "triangles": len(face),
        "frames": len(times),
        "times": (times * 1000).round(8).tolist(),
        "means": (data @ (w / w.sum())).tolist(),
    }
    return {
        "meta.json": json.dumps(meta, allow_nan=False).encode(),
        "xyz.f32": xyz.astype("<f4").tobytes(),
        "triangles.u32": face.astype("<u4").tobytes(),
        "fields.f32": data.tobytes(),
    }


def evaluate(path):
    with ZipFile(path) as archive, TemporaryDirectory() as tmp:
        msh = Path(tmp) / "cell.msh"
        msh.write_bytes(archive.read("heat.mesh.msh"))
        mesh = meshio.read(msh)
        with archive.open("heat.measures/values.csv") as f:
            log = np.genfromtxt(f, delimiter=",", names=True)
    points, tets = mesh.points, mesh.cells_dict["tetra"]
    radii = np.linalg.norm(points, axis=1)
    axis = np.flatnonzero((np.abs(points[:, 1:]) < 1e-6).all(axis=1))
    axis = axis[points[axis, 0].argsort()]
    line = np.clip(radii[axis], A, B)
    layers = np.unique(np.round(radii, 7), return_inverse=True)[1]
    np.testing.assert_allclose(radii, line[layers], rtol=0, atol=1e-7)
    edges = tets[np.isin(tets, axis).sum(axis=1) == 2]
    edges = np.unique(np.sort(edges[np.isin(edges, axis)].reshape(-1, 2)), axis=0)
    np.testing.assert_array_equal(edges, canonical(np.column_stack([axis[:-1], axis[1:]])))
    check(
        set(mesh.field_data) == {"cell-membrane", "exterior-walls", "symmetry", "fluid"},
        "Bad markers",
    )
    tags = mesh.cell_data_dict["gmsh:physical"]
    check(np.all(tags["tetra"] == mesh.field_data["fluid"][0]), "Wrong volume")

    def marked(name):
        return mesh.cells_dict["triangle"][tags["triangle"] == mesh.field_data[name][0]]

    inner = marked("cell-membrane")
    outer = marked("exterior-walls")
    sides = marked("symmetry")
    n = 16 if len(line) == 21 else 32
    nr = len(line) - 1
    check(
        (len(tets), len(inner), len(outer), len(sides))
        == (6 * n * n * nr, 2 * n * n, 2 * n * n, 8 * n * nr),
        "Marker counts",
    )
    np.testing.assert_allclose(radii[inner], A, atol=1e-8, rtol=0)
    np.testing.assert_allclose(radii[outer], B, atol=1e-8, rtol=0)
    np.testing.assert_allclose(
        points[sides, 0], abs(points[sides, 1:]).max(axis=2), atol=1e-8, rtol=0
    )
    volume, wv = integrate(points, tets)
    area, ws = integrate(points, inner)
    t = log["time"]
    check(len(t) in (21, 41), "Unexpected sample count")
    dt = t[1]
    np.testing.assert_allclose(t, np.linspace(0, 0.001, len(t)), atol=1e-16, rtol=0)
    field = read_fields(path, t, points, tets)
    exact = Radial()
    analytic = np.asarray([exact.concentration(line, u) for u in t])
    error = field - analytic[:, layers]
    model = [exact.row(x) for x in t]

    def reference(name):
        return np.array([entry[name] for entry in model])

    exact_interp = np.array([np.interp(A + 0.5, line, row) for row in analytic])
    area_mean = field @ ws / area.sum()
    gradient = gradient_rate(points, tets, inner, field)
    uptake = H * SIX_SECTORS_PMOL * (field @ ws)
    stock = SIX_SECTORS_PMOL * (field @ wv)
    probe = np.array([np.interp(A + 0.5, line, row) for row in field[:, axis]])
    m = log["Statistics_stockPmol_integrate"]
    u = log["Statistics_uptakePmolPerS_integrate"]
    y = log["Points_pointA_field_temperature"]
    c = log["Statistics_surface_mean"]
    g = log["Normal_Heat_Flux_gradient"] * SIX_SECTORS_PMOL
    check(np.all(np.diff(m) < 0) and np.all(np.diff(u) < 0), "Loss or uptake sign")
    for x, z, tol in [
        (stock, m, 1e-5),
        (uptake, u, 5e-4),
        (area_mean, c, 5e-5),
        (probe, y, 5e-5),
        (gradient, g, 0.01),
    ]:
        np.testing.assert_allclose(x, z, atol=tol, rtol=0)
    defect = (
        np.r_[0, (m[1] - m[0]) / dt, (3 * m[2:] - 4 * m[1:-1] + m[:-2]) / (2 * dt)]
        + np.r_[0, u[1:]]
    )
    check(np.max(abs(defect / u)) < 1e-8, "BDF balance")
    fields = {
        "time_s": t,
        "probe_mM": y,
        "exact_probe_mM": reference("probe_mM"),
        "membrane_mM": c,
        "exact_membrane_mM": reference("membrane_mM"),
        "stock_pmol": m,
        "absorbed_pmol": m[0] - m,
        "exact_absorbed_pmol": reference("absorbed_pmol"),
        "uptake_pmol_s": u,
        "exact_uptake_pmol_s": reference("uptake_pmol_s"),
        "gradient_pmol_s": g,
        "bdf_order": np.r_[0, 1, np.full(len(t) - 2, 2)],
        "residual_pmol_s": defect,
        "min_mM": field.min(axis=1),
        "max_mM": field.max(axis=1),
        "max_abs_node_error_mM": np.max(abs(error), axis=1),
        "probe_node_part_mM": probe - exact_interp,
        "probe_interpolation_part_mM": exact_interp - reference("probe_mM"),
        "field_minus_probe_mM": probe - y,
        "field_minus_stock_pmol": stock - m,
        "field_minus_uptake_pmol_s": uptake - u,
        "field_minus_gradient_pmol_s": gradient - g,
    }
    history = [dict(zip(fields, vals, strict=True)) for vals in zip(*fields.values(), strict=True)]
    history[0]["residual_pmol_s"] = ""
    profiles = [
        {
            "time_s": t[i],
            "radius_um": r,
            "distance_um": r - A,
            "concentration_mM": field[i, axis[j]],
            "exact_mM": analytic[i, j],
            "node_error_mM": error[i, axis[j]],
        }
        for i in range(len(t))
        for j, r in enumerate(line)
    ]
    info = {
        "nodes": len(points),
        "tetrahedra": len(tets),
        "membrane_triangles": len(inner),
        "layers": nr,
        "first_layer_nm": 1000 * (line[1] - A),
        "sector_volume_um3": volume.sum(),
        "sector_area_um2": area.sum(),
        "initial_stock_pmol": m[0],
        "exact_initial_pmol": M0,
        "max_relative_bdf_residual": max(abs(defect / u)),
    }
    return history, profiles, info, meridian(points, tets, radii, field, error, t)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path, help="Use a new directory")
    args = parser.parse_args()
    history, profiles, info, scene = evaluate(args.archive)
    args.output.mkdir()
    write_csv(args.output / "history.csv", history)
    write_csv(args.output / "profiles.csv", profiles)
    (args.output / "geometry.json").write_text(json.dumps(info, indent=2, allow_nan=False) + "\n")
    export(args.output / "fields.zip", scene)


if __name__ == "__main__":
    main()
