# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only

"""Compare one steady Heat CSV with the ISO 10211:2017 Annex C benchmarks.

Run python3 check_bridges.py 3 heat.measures/values.csv on a catalog run.
Positive rates point into the solid in cases 2 and 3, out of it in case 4.
Use decimal differences so an exact decimal limit is inclusive.
"""

import argparse
import csv
import sys
from decimal import Decimal as D
from decimal import InvalidOperation
from pathlib import Path


def reference(case):
    """Return surfaces, temperature targets in °C and signed heat rates."""
    if case == 2:
        probes = ["7.1", "0.8", "7.9", "6.3", "0.8", "16.4", "16.3", "16.8", "18.3"]
        return (
            ("bottom", "top"),
            {f"Points_point{k}_field_temperature": D(t) for k, t in zip("ABCDEFGHI", probes)},
            {"bottom": D("9.5")},
        )
    if case == 3:
        # Thermal couplings (W/K), Annex C, Table C.5.
        ac, bc, ab = D("1.781") * 20, D("1.624") * 15, D("2.094") * 5
        return (
            ("alpha", "beta", "gamma"),
            {
                "Statistics_temperature_alpha_min": D("11.32"),
                "Statistics_temperature_beta_min": D("11.11"),
            },
            {"alpha": ac + ab, "beta": bc - ab, "gamma": -(ac + bc)},
        )
    if case == 4:
        return (
            ("Exterior_wall", "Interior_wall"),
            {"Statistics_temperature_Exterior_wall_max": D("0.805")},
            {"Exterior_wall": D("0.540")},
        )
    raise ValueError(f"Unknown thermal bridge {case}")


def measure(row, name):
    """Reject missing cells and nonfinite solver output."""
    try:
        value = D(row[name])
    except (InvalidOperation, TypeError, KeyError) as error:
        raise ValueError(f"Missing or invalid measure {name}") from error
    if not value.is_finite():
        raise ValueError(f"Nonfinite measure {name}")
    return value


def compare(case, row):
    """Keep film and raw gradient comparisons separate, including their sums."""
    walls, temperatures, rates = reference(case)
    for name, target in temperatures.items():
        limit = D("0.005") if case == 4 else D("0.1")
        yield name, "degC", measure(row, name), target, limit

    unit = "W/m" if case == 2 else "W"
    for method in ("gradient", "film"):
        total = D(0)
        for wall in walls:
            if method == "gradient":
                name = f"Normal_Heat_Flux_{wall}"
            elif case == 2 and wall == "bottom":
                name = "Statistics_Inward-Heat-Flux_bottom_integrate"
            else:
                name = f"Statistics_film_{wall}_integrate"
            value = measure(row, name)
            total += value
            if wall in rates:
                target = rates[wall]
                limit = D("0.1") if case == 2 else abs(target) / 100
                yield name, unit, value, target, limit
        # The signed balance is a diagnostic separate from the reference tests.
        yield f"{method}_sum", unit, total, D(0), None


def read_steady(path):
    """Read exactly one row of scalar measures from one mesh."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        keys = reader.fieldnames or []
        row = next(reader, None)
        if not row or next(reader, None) is not None:
            raise ValueError("Expected one steady-state row")
        if len(set(keys)) != len(keys) or None in row or None in row.values():
            raise ValueError("Duplicate column or malformed row")
        return row


def extrema(case, path):
    """Check P1 boundary extrema independently of the quadrature samples."""
    required = {
        2: {},
        3: {"alpha": ("min_C", D("11.32")), "beta": ("min_C", D("11.11"))},
        4: {"Exterior_wall": ("max_C", D("0.805"))},
    }[case]
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    data = {row["surface"]: row for row in rows}
    if set(data) != set(reference(case)[0]) or len(data) != len(rows):
        raise ValueError("Missing or repeated boundary")
    for wall, (name, target) in required.items():
        limit = D("0.005") if case == 4 else D("0.1")
        yield f"vertex_{wall}_{name}", "degC", measure(data[wall], name), target, limit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=int, choices=[2, 3, 4])
    parser.add_argument("csv", type=Path)
    parser.add_argument("--surface", type=Path, help="independent recheck_fields.py CSV")
    args = parser.parse_args()
    try:
        checks = list(compare(args.case, read_steady(args.csv)))
        if args.surface:
            checks.extend(extrema(args.case, args.surface))
    except (OSError, ValueError, csv.Error, KeyError) as error:
        parser.error(str(error))
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["quantity", "unit", "value", "target", "difference", "absolute_limit", "status"])
    failed = False
    for name, unit, value, target, limit in checks:
        delta = value - target
        status = "balance"
        if limit is not None:
            status = "inside" if abs(delta) <= limit else "outside"
            failed |= status == "outside"
        writer.writerow([name, unit, value, target, delta, limit, status])
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
