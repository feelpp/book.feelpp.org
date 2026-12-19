# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Calculate the last reverse-to-forward crossing from Fluid sample tables.

Run with Python 3.10 or later. Give the folder containing the table.*.csv files
from one calculation. Without arguments, use the packaged fluid.measures folder.
The samples on each line are taken from the solver, before exporting to EnSight.
"""

import csv
import json
import sys
from itertools import pairwise
from math import isclose, isfinite
from pathlib import Path


def samples(folder, label, vertical=False):
    """Read coordinates and horizontal velocities ordered along the line."""
    with (folder / f"table.{label}.0.csv").open(newline="") as stream:
        rows = csv.DictReader(stream)
        prefix = f"Points_{label}_"
        result = []
        for row in rows:
            coordinate = float(row[prefix + "coordinates_" + str(int(vertical))])
            value = float(row[prefix + "field_velocity_0"])
            if not (isfinite(coordinate) and isfinite(value)):
                raise ValueError(f"{label} has a non-finite value")
            result.append((coordinate, value))
    if not result or any(a >= b for (a, _), (b, _) in pairwise(result)):
        raise ValueError(f"Expected ordered coordinates along {label}")
    return result


def crossing(points):
    """Locate the end of the main recirculation zone by linear interpolation."""
    minimum = min(range(len(points)), key=lambda i: points[i][1])
    roots = [
        x - u * (xn - x) / (un - u)
        for (x, u), (xn, un) in pairwise(points[minimum:])
        if u < 0 <= un
    ]
    if not roots:
        raise ValueError("No reattachment in the sampled range")
    return roots[-1]


def measure(folder):
    """Report the three observed crossings and a wall intercept estimate."""
    lines = [samples(folder, "floor" + str(k)) for k in (1, 2, 4)]
    for line in lines:
        if len(line) != 491 or not isclose(line[0][0], 0.05) or not isclose(line[-1][0], 4.95):
            raise ValueError("Expected 491 points at intervals of 0.01 step heights")
    a, b, c = map(crossing, lines)
    # First-order extrapolation in wall distance, using the two nearest lines.
    return {"d01": a, "d02": b, "d04": c, "wall": 2 * a - b, "min_u02": min(u for x, u in lines[1])}


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("fluid.measures")
    print(json.dumps(measure(path), indent=2))
