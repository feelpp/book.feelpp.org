"""Check the triangulated cylinder wall in a frame at its initial axis.

Run with Python 3.10+ and redirect standard output to a CSV file. No mesh
extension is applied to the interior. All coordinates and distances are in m.
"""

import csv
import math
import sys

RADIUS = 0.1
HEIGHT = 0.2
AMPLITUDE = 0.2
FREQUENCY = 20
STEPS = 40
CYCLES = 2


def wall(sectors, layers):
    """Split each surface panel along the same diagonal, normal away from the axis."""
    points, faces = [], []
    for layer in range(layers + 1):
        for i in range(sectors):
            theta = math.tau * i / sectors
            points.append(
                (RADIUS * math.cos(theta), RADIUS * math.sin(theta), HEIGHT * layer / layers)
            )
            if layer < layers:
                a = layer * sectors + i
                b = layer * sectors + (i + 1) % sectors
                faces.extend(((a, b, b + sectors), (a, b + sectors, a + sectors)))
    return points, faces


def measure(points, faces, shift):
    """Measure worst triangle angle, lateral area and chord midpoint error."""
    smallest, area, gap = math.pi, 0.0, 0.0
    for i, j, k in faces:
        a, b, c = points[i], points[j], points[k]
        ux, uy, uz = (q - p for p, q in zip(a, b))
        vx, vy, vz = (q - p for p, q in zip(a, c))
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        if nx * a[0] + ny * (a[1] - shift) <= 0:
            raise ValueError("Degenerate or reversed wall triangle")
        twice_area = math.hypot(nx, ny, nz)
        area += twice_area / 2
        # The smallest angle lies opposite the shortest side.
        lengths = sorted((math.dist(a, b), math.dist(b, c), math.dist(c, a)))
        angle = math.asin(twice_area / (lengths[1] * lengths[2]))
        smallest = min(smallest, angle)
        # Select the horizontal edge of each right triangle.
        p, q = (a, b) if a[2] == b[2] else (b, c)
        r = math.hypot((p[0] + q[0]) / 2, (p[1] + q[1]) / 2 - shift)
        gap = max(gap, RADIUS - r)
    return math.degrees(smallest), area, gap


def records(sectors, layers):
    initial, faces = wall(sectors, layers)
    chord = 2 * RADIUS * math.sin(math.pi / sectors)
    dz = HEIGHT / layers
    expected = (
        math.degrees(math.atan(min(chord / dz, dz / chord))),
        sectors * chord * HEIGHT,
        RADIUS * (1 - math.cos(math.pi / sectors)),
    )
    for step in range(CYCLES * STEPS + 1):
        time = step / (FREQUENCY * STEPS)
        shift = AMPLITUDE * math.sin(math.tau * FREQUENCY * time)
        # Absolute displacement from the same reference at every step.
        moved = [(x, y + shift, z) for x, y, z in initial]
        values = measure(moved, faces, shift)
        if any(
            abs(q - ref) > eps
            for q, ref, eps in zip(values, expected, (1e-10, 1e-12, 1e-12))
        ):
            raise ValueError(f"Geometry check failed at step {step}")
        travel = max(math.dist(a, b) for a, b in zip(initial, moved))
        if abs(travel - abs(shift)) > 1e-12 or (step % STEPS == 0 and travel > 1e-12):
            raise ValueError(f"Wall motion check failed at step {step}")
        angle, area, gap = values
        yield (
            sectors, layers, len(faces), f"{time:.5f}", f"{shift:.10f}",
            f"{angle:.7f}", f"{area:.10f}", f"{gap:.10f}", f"{travel:.10f}",
        )


def main():
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow((
        "sectors", "layers", "triangles", "time_s", "delta_y_m",
        "min_angle_deg", "area_m2", "max_chord_gap_m", "max_travel_m",
    ))
    for sectors, layers in ((16, 5), (32, 10), (64, 20)):
        writer.writerows(records(sectors, layers))


if __name__ == "__main__":
    main()
