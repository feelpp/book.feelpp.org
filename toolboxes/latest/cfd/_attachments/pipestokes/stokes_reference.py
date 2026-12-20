"""Reproduce the channel profile and helical tube mesh checks using Python 3.9+.

The input constants are those of the two historical Fluid cases in the manual.
No solver fields are read or inferred. CSV or SVG is written to standard output.
"""

import argparse
import csv
import hashlib
import io
import math
import struct
import sys
from pathlib import Path

MESH_SHA256 = "49c3dd4f7bac8ec12d07acb7e6d1b08079225209be0e094cacc7e8522947b993"
INK, BLUE, ORANGE = "#143350", "#036d87", "#ae4919"


def channel():
    """Evaluate the two inlet expressions and exact outlet shear in SI units."""
    h, length, peak, mu = 1.0, 5.0, 1.0, 1.0
    a = 4 * peak / h**2
    original = peak / (h - h / 2) * (h / 2)
    rows = []
    for i in range(101):
        y = h * i / 100
        shape = y * (h - y)
        rows.append((y, original * shape, a * shape, mu * a * (h - 2 * y)))
    # Simpson integration is exact for this quadratic.
    flux = h * (rows[0][2] + 4 * rows[50][2] + rows[-1][2]) / 6
    assert math.isclose(flux, 2 * h * peak / 3)
    assert math.isclose(2 * mu * a * length, 40)
    assert math.isclose(peak * math.sqrt(8 * length * h / 15), 1.63299316185544)
    return rows


def end_faces(data):
    """Read only the pinned little-endian Gmsh 2.2 mesh with spring.cfg scaling."""
    if hashlib.sha256(data).hexdigest() != MESH_SHA256:
        raise ValueError(
            "Expected the archived spring.msh. Check the file and its SHA-256."
        )
    stream = io.BytesIO(data)
    stream.seek(data.index(b"$Nodes\n") + len(b"$Nodes\n"))
    nodes = {}
    for _ in range(int(stream.readline())):
        number, *xyz = struct.unpack("<i3d", stream.read(28))
        nodes[number] = tuple(x * 1e-2 for x in xyz)
    stream.seek(data.index(b"$Elements\n") + len(b"$Elements\n"))
    remaining = int(stream.readline())
    caps = {2: [], 4: []}
    counts = {}
    while remaining:
        kind, count, tags = struct.unpack("<iii", stream.read(12))
        size = {1: 2, 2: 3, 4: 4}[kind]
        element = struct.Struct(f"<{1 + tags + size}i")
        for _ in range(count):
            values = element.unpack(stream.read(element.size))
            group = values[1]
            counts[kind, group] = counts.get((kind, group), 0) + 1
            if kind == 2 and group in caps:
                caps[group].append(tuple(nodes[i] for i in values[-3:]))
        remaining -= count
    assert len(nodes) == 13195 and counts[4, 6] == 47323 and counts[2, 1] == 19784
    return caps


def subtract(a, b):
    return tuple(x - y for x, y in zip(a, b))


def cross(u, v):
    return tuple(u[i - 2] * v[i - 1] - v[i - 2] * u[i - 1] for i in range(3))


def area(triangle):
    a, b, c = triangle
    return math.hypot(*cross(subtract(b, a), subtract(c, a))) / 2


def coil(caps):
    """Use the same prescribed flux magnitude on each cap, without a CFD solve."""
    flow, rho, mu = 1e-9, 1056, 6e-3
    for tag, name in [(2, "markerBottom"), (4, "markerTop")]:
        triangles = caps[tag]
        section = math.fsum(map(area, triangles))
        diameter = 2 * math.sqrt(section / math.pi)
        speed = flow / section
        yield (
            name,
            len(triangles),
            section,
            diameter,
            speed,
            rho * speed * diameter / mu,
        )


def label(x, y, text, color=INK, size=20):
    print(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}">{text}</text>')


def plot_channel(rows):
    label(360, 36, "Inlet speed (m/s)", size=24)
    for i in range(5):
        y = 314 - 61 * i
        print(f'<path d="M75 {y}h585" stroke="#dbe5ed"/>')
        label(47, y + 6, f"{i / 4:g}", size=17)
        label(75 + i * 146.25, 341, f"{i / 4:g}", size=17)
    label(360, 371, "Height y (m)")
    for col, color in [(1, ORANGE), (2, BLUE)]:
        path = " ".join(f"{75 + r[0] * 585:.2f},{314 - r[col] * 244:.2f}" for r in rows)
        print(
            f'<polyline points="{path}" stroke="{color}" stroke-width="4" fill="none"/>'
        )
    label(367, 111, "Corrected  1.00", BLUE)
    label(367, 233, "Original  0.25", ORANGE)


def plot_coil(caps, rows):
    label(360, 38, "Helical tube end faces", size=25)
    for tag, x, color, row in zip((2, 4), (190, 530), (BLUE, ORANGE), rows):
        triangles = caps[tag]
        # Orthogonal projection onto a local plane. Areas use the full 3D triangles.
        a, b, c = triangles[0]
        u = subtract(b, a)
        v = cross(cross(u, subtract(c, a)), u)
        basis = [tuple(xi / math.hypot(*e) for xi in e) for e in (u, v)]
        points = {p for tri in triangles for p in tri}
        center = tuple((min(d) + max(d)) / 2 for d in zip(*points))
        projected = {}
        for p in points:
            dx, dy = [sum(i * j for i, j in zip(subtract(p, center), e)) for e in basis]
            projected[p] = f"{x + 112000 * dx:.2f},{175 - 112000 * dy:.2f}"
        for tri in triangles:
            pts = " ".join(projected[p] for p in tri)
            print(
                f'<polygon points="{pts}" stroke="{color}" fill="{color}" fill-opacity=".08"/>'
            )
        label(x, 326, row[0], color, 22)
        label(x, 358, f"{row[1]} triangles · {row[2] * 1e6:.4f} mm²", size=18)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["channel", "coil"])
    parser.add_argument(
        "--mesh", type=Path, help="Local copy of spring.msh for the coil"
    )
    parser.add_argument(
        "--svg", action="store_true", help="Draw the data instead of writing CSV"
    )
    args = parser.parse_args()
    if args.case == "coil":
        if not args.mesh:
            parser.error("coil requires --mesh spring.msh")
        faces = end_faces(args.mesh.read_bytes())
        rows = list(coil(faces))
        header = "marker,triangles,area_m2,equivalent_diameter_m,bulk_speed_m_s,Re_D"
    else:
        rows = channel()
        header = "y_m,original_m_s,corrected_m_s,outlet_shear_Pa"
    if args.svg:
        print(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 390" '
            'width="720" height="390" font-family="sans-serif" text-anchor="middle">'
        )
        print('<rect width="720" height="390" fill="#f7fafc"/>')
        if args.case == "coil":
            plot_coil(faces, rows)
        else:
            plot_channel(rows)
        print("</svg>")
    else:
        print(header)
        csv.writer(sys.stdout, lineterminator="\n").writerows(rows)


if __name__ == "__main__":
    main()
