# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Measure complete CFD3 lift cycles directly from fluid.measures/values.csv."""

import argparse
import csv
import math
from bisect import bisect_left, bisect_right
from itertools import pairwise
from pathlib import Path


def history(path):
    """Read loads on the obstacle in N/m and the pressure difference B minus A in Pa."""
    with path.open(newline="") as stream:
        values = [
            (
                float(row["time"]),
                -float(row["drag_wall2"]),
                -float(row["lift_wall2"]),
                float(row["Points_pointB_field_pressure"]) - float(row["Points_pointA_field_pressure"]),
            )
            for row in csv.DictReader(stream)
        ]
    if len(values) < 3 or not all(math.isfinite(x) for sample in values for x in sample):
        raise ValueError("Expected finite time, drag, lift and pressure samples")
    dt = values[1][0] - values[0][0]
    if dt <= 0 or any(not math.isclose(b[0] - a[0], dt, abs_tol=1e-10) for a, b in pairwise(values)):
        raise ValueError("Missing or irregular time samples")
    return values


def crossings(values):
    """Interpolate rising zeros of obstacle lift after the two-second velocity ramp."""
    for a, b in pairwise(values):
        if a[2] <= 0 < b[2]:
            weight = -a[2] / (b[2] - a[2])
            t = a[0] + weight * (b[0] - a[0])
            if t >= 2.0:
                yield t, a[1] + weight * (b[1] - a[1])


def quadratic_amplitude(values, low, high):
    """Interpolate extrema on uniformly spaced interior triples only."""
    candidates = [low, high]
    for left, middle, right in zip(values, values[1:], values[2:]):
        if (middle - left) * (right - middle) < 0:
            curvature = left - 2 * middle + right
            candidates.append(middle - (right - left) ** 2 / (8 * curvature))
    return (max(candidates) - min(candidates)) / 2


def cycles(values):
    """Keep the original samples between consecutive zeros, plus the two endpoints."""
    times = [r[0] for r in values]
    for (a, drag_a), (b, drag_b) in pairwise(crossings(values)):
        inner = values[bisect_right(times, a):bisect_left(times, b)]
        if len(inner) < 4:
            raise ValueError("Too few samples to measure a cycle")
        result = {"start_s": a, "end_s": b, "frequency_Hz": 1 / (b - a)}
        for j, field, ends in [(1, "drag", (drag_a, drag_b)), (2, "lift", (0.0, 0.0))]:
            samples = [v[j] for v in inner]
            low, high = min(min(samples), *ends), max(max(samples), *ends)
            result[field + "_N_per_m"] = (high + low) / 2
            result[field + "_amplitude_N_per_m"] = (high - low) / 2
            result[field + "_quadratic_amplitude_N_per_m"] = quadratic_amplitude(samples, low, high)
        yield result


def write_report(rows, output):
    if not rows:
        raise ValueError("No complete cycles after the ramp")
    with output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: format(x, ".12g") for key, x in row.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Full solver measurement CSV")
    parser.add_argument("output", type=Path, help="Output CSV with one row per complete cycle")
    args = parser.parse_args()
    write_report(list(cycles(history(args.input))), args.output)
