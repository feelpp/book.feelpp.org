"""Verify the helical-tube run and rebuild its two views from EnSight."""
import argparse
import csv
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np
import scene
import stokes_reference as mesh
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkCommonDataModel import vtkCylinder
from vtkmodules.vtkFiltersGeneral import vtkClipDataSet

RECIPE = {
    "title": "Helical tube · Stokes flow",
    "fields": [
        {"association": "point", "name": "Pressure", "unit": "Pa", "source": "fluid.pressure"},
        {"association": "point", "name": "Speed", "unit": "mm/s", "source": "fluid.velocity",
         "component": "norm", "scale": 1000},
    ],
}
Q = 1e-9


def inlet(faces):
    """Check all quadratic rim nodes and integrate the inlet trace at edge midpoints."""
    area_vectors = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]) / 2
    normal = area_vectors.sum(axis=0)
    normal /= np.linalg.norm(normal)
    areas = np.linalg.norm(area_vectors, axis=1)
    center = np.average(faces.mean(axis=1), weights=areas, axis=0)
    edges = Counter(tuple(sorted((tuple(a), tuple(b)))) for face in faces
                    for a, b in zip(face, np.roll(face, -1, axis=0)))
    rim = np.array([edge for edge, count in edges.items() if count == 1])
    radius = 0.00090
    nodes = np.vstack((rim.reshape(-1, 3), rim.mean(axis=1)))
    if np.min(np.linalg.norm(nodes - center, axis=1)) <= radius or normal[2] >= 0:
        raise ValueError("Check inlet orientation and wall compatibility")
    # The vertex basis functions integrate to zero on a P2 triangle.
    mids = (faces + np.roll(faces, -1, axis=1)) / 2
    weights = np.maximum(0, 1 - np.sum((mids - center)**2, axis=2) / radius**2)
    effective = weights.mean(axis=1) @ (area_vectors @ normal)
    print(f"Inlet area weighted by the P2 profile: {effective * 1e6:.8f} mm²")
    return center, -normal * Q / effective, radius


def verify(inputs, run):
    catalog = json.loads((inputs / "catalog.json").read_text())
    folder = inputs / "fluid/helical-tube"
    for name, digest in catalog["examples"]["fluid helical-tube"]["files"].items():
        if sha256((folder / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Input mismatch for {name}")
    caps = mesh.end_faces((folder / "spring.msh").read_bytes())
    with (run / "fluid.measures/values.csv").open(newline="") as stream:
        row, = csv.DictReader(stream)
    flux = np.array([float(row["flowrate_" + marker])
                     for marker in ("markerBottom", "markerTop", "wall")])
    np.testing.assert_allclose(flux / Q, [-1, 1, 0], atol=1e-8, rtol=0)
    print("Signed fluxes (m³/s):", flux, "  Net / Q:", flux.sum() / Q)
    grid, = scene.read_mesh(run / "fluid.exports/Export.case", 0)
    if (grid.GetNumberOfPoints(), grid.GetNumberOfCells()) != (13195, 47323):
        raise ValueError("Unexpected volume mesh")
    xyz = vtk_to_numpy(grid.GetPoints().GetData())
    p = vtk_to_numpy(grid.GetPointData().GetArray("fluid.pressure"))
    u = vtk_to_numpy(grid.GetPointData().GetArray("fluid.velocity"))
    if not all(np.isfinite(a).all() for a in (xyz, p, u)):
        raise ValueError("Non-finite field or position")
    np.testing.assert_allclose(np.ptp(xyz[:, 2]), 0.045083, atol=1e-7)
    center, velocity, radius = inlet(np.array(caps[2]))
    means = []
    for tag, marker in ((2, "markerBottom"), (4, "markerTop")):
        faces = np.array(caps[tag])
        # EnSight stores coordinates in single precision and may reorder nodes.
        ids = np.array([[np.linalg.norm(xyz - point, axis=1).argmin()
                         for point in tri] for tri in faces])
        np.testing.assert_allclose(xyz[ids], faces, rtol=0, atol=3e-9)
        if tag == 2:
            profile = np.maximum(0, 1 - np.sum((faces - center)**2, axis=2) / radius**2)
            np.testing.assert_allclose(u[ids], profile[:, :, None] * velocity, atol=1e-10)
        areas = [mesh.area(t) for t in faces]
        mean = np.average(p[ids].astype(float).mean(axis=1), weights=areas)
        np.testing.assert_allclose(mean, float(row[f"Statistics_p_{marker}_mean"]),
                                   rtol=0, atol=1e-6)
        means.append(mean)
    print(f"EnSight pressure check (Pa): {means[0]:.8f} - {means[1]:.8f} = {means[0]-means[1]:.8f}")
    # Regression check for this mesh and this particular inlet trace only.
    np.testing.assert_allclose(means[0] - means[1], 3.54546133, rtol=1e-5)
    return grid


def cutaway(grid):
    cylinder = vtkCylinder()
    cylinder.SetAxis(0, 0, 1)
    cylinder.SetCenter(0, 0, 0)
    cylinder.SetRadius(0.005)
    clip = vtkClipDataSet()
    clip.SetInputData(grid)
    clip.SetClipFunction(cylinder)
    clip.InsideOutOn()
    clip.Update()
    cut = clip.GetOutput()
    # Rotate only the display coordinates so that the coil axis points up.
    points = vtk_to_numpy(cut.GetPoints().GetData())
    points[:] = points[:, [0, 2, 1]] * [1, 1, -1]
    cut.GetPoints().Modified()
    return cut


def plot(surface, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import TriMesh
    from matplotlib.colors import LinearSegmentedColormap, Normalize
    from matplotlib.tri import Triangulation

    xyz = vtk_to_numpy(surface.GetPoints().GetData()).astype(float) * 1000
    triangles = vtk_to_numpy(surface.GetPolys().GetData()).reshape(-1, 4)[:, 1:]
    angle = np.deg2rad(22)
    c, s = np.cos(angle), np.sin(angle)
    projection = xyz @ np.array([[1, 0, 0], [0, c, s], [0, -s, c]])
    faces = triangles[np.argsort(projection[triangles, 2].mean(axis=1))]
    cmap = LinearSegmentedColormap.from_list(
        "field", ["#222462", "#245ebb", "#149eb2", "#4bc18a", "#b8d85d", "#ffdf58"])
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 6.4), layout="constrained")
    for ax, field in zip(axes, RECIPE["fields"]):
        name = field["name"]
        data = vtk_to_numpy(surface.GetPointData().GetArray(name))
        lo, hi = data.min(), data.max()
        if not (lo < hi and (name != "Speed" or hi > 0.5)):
            raise ValueError(f"Invalid range for {name}")
        norm = Normalize(lo, hi)
        # Draw from back to front using the same triangles as the interactive scene.
        triangles_2d = Triangulation(projection[:, 0], projection[:, 1], triangles=faces)
        polygons = TriMesh(triangles_2d, cmap=cmap, norm=norm)
        polygons.set_array(data)
        ax.add_collection(polygons)
        ax.autoscale_view()
        ax.margins(0.04)
        ax.set_aspect("equal")
        ax.set_axis_off()
        ax.set_title(f"{name} ({field['unit']})", fontsize=15, color="#183759", weight="bold")
        bar = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=cmap), ax=ax,
                           shrink=0.76, aspect=21, pad=0.06)
        bar.outline.set_visible(False)
        bar.ax.tick_params(labelsize=12, colors="#304c67", length=0, pad=6)
    fig.savefig(output / "helical-tube.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def render(grid, output):
    output.mkdir(parents=True, exist_ok=True)
    cut = cutaway(grid)
    plot(scene.surface(cut, RECIPE), output)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        print(scene.export([cut], RECIPE, folder))
        with ZipFile(output / "helical-tube.vtkjs", "w") as archive:
            for path in sorted(folder.rglob("*")):
                if path.is_file():
                    archive.writestr(ZipInfo(path.relative_to(folder).as_posix()),
                                     path.read_bytes(), compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=Path("v0.112.0"))
    parser.add_argument("--run", type=Path, default=Path("run"))
    parser.add_argument("--render", type=Path)
    args = parser.parse_args()
    result = verify(args.inputs, args.run)
    if args.render:
        render(result, args.render)
