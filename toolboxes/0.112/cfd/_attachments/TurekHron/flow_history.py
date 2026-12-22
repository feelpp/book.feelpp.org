"""Time-weighted measurements for the Fluid start-up example. Requires Python 3.10+."""

import argparse
import csv
import math
from itertools import pairwise
from pathlib import Path


def window(path, start, stop, max_step):
    """Use recorded endpoints and reject broken histories before integration."""
    if not all(map(math.isfinite, (start, stop, max_step))) or start >= stop or max_step <= 0:
        raise ValueError("Choose a finite, positive duration and step bound")
    with path.open(encoding="utf-8", newline="") as stream:
        samples = csv.DictReader(stream)
        keys = samples.fieldnames or []
        if "time" not in keys or len(keys) != len(set(keys)):
            raise ValueError("Expected distinct column names including time")
        rows = list(samples)
    times = [float(row["time"]) for row in rows]
    if not all(map(math.isfinite, times)) or any(b <= a for a, b in pairwise(times)):
        raise ValueError("Check timestamps and restart overlaps")
    tol = max_step * 1e-8
    first, = (i for i, t in enumerate(times) if abs(t - start) <= tol)
    last, = (i for i, t in enumerate(times) if abs(t - stop) <= tol)
    if first >= last or any(b - a > max_step + tol for a, b in pairwise(times[first:last + 1])):
        raise ValueError("The chosen window has missing samples or invalid duration")
    return times[first:last + 1], rows[first:last + 1]


def stats(times, values):
    """Apply trapezoidal weights to samples and to squared, centred samples."""
    if len(values) != len(times) or not all(map(math.isfinite, values)):
        raise ValueError("Missing or non-finite observations")

    def integral(signal):
        return math.fsum((b - a) * (x + y) / 2
                         for (a, b), (x, y) in zip(pairwise(times), pairwise(signal), strict=True))

    duration = times[-1] - times[0]
    total = integral(values)
    mean = total / duration
    fluctuation = math.sqrt(integral([(v - mean) ** 2 for v in values]) / duration)
    return total, mean, fluctuation


def quantities(rows, columns):
    """Map the two probe locations and the fluid-side wall loads to named series."""
    def series(key):
        return [float(r[key]) for r in rows]

    if columns:
        return {key: series(key) for key in columns}
    a, b = (series(f"Points_point{k}_field_pressure") for k in ("A", "B"))
    drag = series("drag_wall2")
    return {
        "Pressure B - A (Pa)": [y - x for x, y in zip(a, b, strict=True)],
        "Fluid drag (N/m)": drag,
        "Fluid lift (N/m)": series("lift_wall2"),
        "Downstream load on the obstacle (N/m)": [-x for x in drag],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--start", type=float, default=0.0)
    parser.add_argument("--stop", type=float, default=0.1)
    parser.add_argument("--max-step", type=float, default=0.01)
    parser.add_argument("--column", action="append", help="Summarize this raw column instead")
    args = parser.parse_args()
    times, rows = window(args.csv, args.start, args.stop, args.max_step)
    print(f"{len(times)} samples, {times[0]:g} to {times[-1]:g} s. Integral units include seconds.")
    for name, values in quantities(rows, args.column).items():
        total, mean, fluctuation = stats(times, values)
        print(f"{name}: mean {mean:.8g}, fluctuation RMS {fluctuation:.8g}, "
              f"integral {total:.8g}, final {values[-1]:.8g}")


if __name__ == "__main__":
    main()
