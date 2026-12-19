# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Compare the four velocity profiles from the Elman–Tuminaro step study.

From the directory containing profiles.csv and lengths.csv, run
python3 compare_elman.py to check inlet data and reattachment. Add --plot for the figures.
The audit requires only the Python standard library. The plot uses Matplotlib.
"""

import csv
import math
import sys
from collections import defaultdict
from pathlib import Path

from check_elman import crossing


def read_tables(root):
    """Check all floor crossings and organize solver traces for the plot."""
    curves = defaultdict(list)
    with (root / "profiles.csv").open(newline="") as src:
        for row in csv.DictReader(src):
            curves[row["case"], row["line"]].append(
                (float(row["coordinate"]), float(row["u"]))
            )
    with (root / "lengths.csv").open(newline="") as src:
        rows = list(csv.DictReader(src))
    if len(rows) != 4 or len(curves) != 44:
        raise ValueError("Expected 4 runs with 11 lines each")
    for row in rows:
        case = row["case"]
        for level in ("1", "2", "4"):
            values = curves[case, "floor" + level]
            if len(values) != 491:
                raise ValueError("Expected 491 points per near-wall profile")
            if not math.isclose(
                crossing(values), float(row["d0" + level]), abs_tol=1e-8
            ):
                raise ValueError(f"{case} has an inconsistent crossing on floor{level}")
        wall = 2 * float(row["d01"]) - float(row["d02"])
        if not math.isclose(wall, float(row["wall"]), abs_tol=1e-8):
            raise ValueError(f"{case} has an inconsistent wall extrapolation")
    return curves, rows


def inlet_comparison(curves):
    """Compare the two inlet lines with the prescribed trace at each probe."""
    for (case, line), samples in sorted(curves.items()):
        if line != "inletLine":
            continue
        if len(samples) != 101:
            raise ValueError(f"{case} needs 101 inlet probes")
        for i, (y, u) in enumerate(samples):
            if not math.isclose(y, i / 100, abs_tol=1e-10):
                raise ValueError(f"{case} has an unexpected probe at y={y}")
            # At the duct midplane 24 z (1-z) reduces to 6.
            prescribed = 6 * y * (1 - y)
            yield case, y, u, prescribed, u - prescribed


def plot_inlet(curves, target):
    """Display both inlet checks, with signed errors on a common scale."""
    import matplotlib.pyplot as plt

    navy, blue, warm = "#122e45", "#4868a3", "#ba481f"
    fig, axes = plt.subplots(
        2, 2, figsize=(11, 6.6), sharex=True, gridspec_kw={"height_ratios": [2.15, 1]}
    )
    fig.subplots_adjust(
        left=0.1, right=0.97, top=0.78, bottom=0.12, hspace=0.36, wspace=0.23
    )
    fig.text(
        0.04,
        0.93,
        "Does the inlet match the imposed profile?",
        weight="bold",
        fontsize=19,
        color=navy,
    )
    fig.text(
        0.04,
        0.88,
        "Axial velocity at x/S = −1     ·     101 samples per inlet line",
        fontsize=13,
        color="#496679",
    )
    checks = list(inlet_comparison(curves))
    for j, dim in enumerate((2, 3)):
        velocity, error = axes[:, j]
        for ax in (velocity, error):
            ax.grid(color="#e1e9ed", lw=0.8)
            ax.set_axisbelow(True)
            for s in ax.spines.values():
                s.set_visible(False)
            ax.tick_params(length=0, pad=5, colors="#425e74")
        velocity.set_title(
            "2D   ·   planar channel" if dim == 2 else "3D   ·   duct at z/S = 0.5",
            loc="left",
            color=navy,
            pad=11,
            weight="bold",
        )
        velocity.set(ylim=(-0.08, 1.63), yticks=[0, 0.5, 1, 1.5])
        ys = [i / 500 for i in range(501)]
        velocity.plot(
            ys, [6 * y * (1 - y) for y in ys], color=navy, lw=2, label="Prescribed"
        )
        error.axhline(0, color=navy, lw=0.8)
        error.set(
            xlabel="Height  y/S",
            xlim=(-0.015, 1.015),
            ylim=(-4.4, 4.4),
            yticks=[-4, -2, 0, 2, 4],
        )
        for letter, color, marker, offset in (("a", blue, "o", 0), ("b", warm, "^", 5)):
            key = f"step-elman-{dim}d-{letter}"
            y, u, d = zip(
                *((y, u, delta) for case, y, u, ref, delta in checks if case == key)
            )
            velocity.plot(
                y[offset::10],
                u[offset::10],
                marker,
                ms=6.5,
                color=color,
                mfc="white",
                mew=1.6,
                label=f"Mesh {letter.upper()}",
            )
            error.plot(
                y,
                [v * 1e4 for v in d],
                color=color,
                lw=1.8 if letter == "a" else 1.3,
                ls="-" if letter == "a" else "--",
                marker=marker,
                ms=4,
                markevery=(offset, 10),
            )
        velocity.legend(
            loc="lower center",
            frameon=False,
            fontsize=9,
            ncol=3,
            columnspacing=1.0,
            handlelength=1.6,
        )
    axes[0, 0].set_ylabel("Axial velocity  u")
    axes[1, 0].set_ylabel("Signed error  × 10⁴")
    fig.savefig(target, dpi=150)
    plt.close(fig)


def plot(curves, rows, target):
    """Compare planar and midplane samples using their own velocity axes."""
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(
        2, 2, figsize=(12, 6.95), gridspec_kw={"width_ratios": [1.55, 1]}
    )
    navy, blue, warm, teal = "#122e45", "#4868a3", "#ca542b", "#04796e"
    fig.subplots_adjust(
        left=0.085, right=0.97, top=0.80, bottom=0.105, hspace=0.51, wspace=0.26
    )
    fig.text(
        0.028,
        0.939,
        "Where does the flow turn downstream?",
        fontsize=20,
        color=navy,
        weight="bold",
    )
    fig.text(
        0.03,
        0.885,
        "Axial velocity near the floor and across the first downstream section",
        fontsize=13,
        color="#496679",
    )
    for i, dim in enumerate((2, 3)):
        left, right = axes[i]
        for ax in (left, right):
            ax.grid(color="#e1e9ed", lw=0.8)
            ax.set_axisbelow(True)
            for s in ax.spines.values():
                s.set_visible(False)
            ax.tick_params(length=0, pad=5, colors="#425e74")
        left.set_title(
            "2D   ·   planar channel" if dim == 2 else "3D   ·   midplane of the duct",
            color=navy,
            loc="left",
            weight="bold",
            pad=10,
        )
        right.set_title(
            "Velocity at x/S = 0.5", loc="left", weight="bold", color=navy, pad=10
        )
        left.axhline(0, color="#6b8498", lw=0.9)
        right.axvline(0, color="#6b8498", lw=0.9)
        for label, colour, style in (("b", teal, "-"), ("a", blue, "--")):
            key = f"step-elman-{dim}d-{label}"
            x, u = zip(*curves[key, "floor2"])
            y, v = zip(*curves[key, "section0"])
            record = next(r for r in rows if r["case"] == key)
            if label == "b":
                xr = float(record["d02"])
                left.fill_between(
                    x, u, 0, where=[n < 0 for n in u], interpolate=True, color="#d2ede6"
                )
                left.axvline(xr, color=warm, lw=1.2, ls=":")
                left.scatter(xr, 0, s=55, edgecolors="white", color=warm, zorder=6)
                left.text(
                    xr + 0.09,
                    0.15 if dim == 2 else 0.06,
                    f"x/S = {xr:.4f}",
                    color=warm,
                    weight="bold",
                    transform=left.get_xaxis_transform(),
                )
            legend = f"{label.upper()}   {int(record['cells']):,} cells"
            left.plot(
                x,
                u,
                color=colour,
                ls=style,
                lw=2.2 if label == "b" else 1.4,
                label=legend,
            )
            right.plot(v, y, color=colour, ls=style, lw=2.2 if label == "b" else 1.4)
        left.set(
            xlabel="Distance from the step  x/S",
            ylabel="u   at   y/S = −0.98",
            xlim=(0, 5),
        )
        right.set(xlabel="Axial velocity  u", ylabel="Height  y/S", ylim=(-1, 1))
        left.legend(frameon=False, loc="upper left", ncol=2, fontsize=9)
    fig.savefig(target, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    curves, rows = read_tables(Path.cwd())
    for row in rows:
        case = row["case"]
        maximum = max(
            abs(line[-1]) for line in inlet_comparison(curves) if line[0] == case
        )
        print(
            case,
            "max inlet error",
            maximum,
            "near floor",
            row["d02"],
            "wall estimate",
            row["wall"],
        )
    if "--plot" in sys.argv:
        plot(curves, rows, "reattachment.png")
        plot_inlet(curves, "inlet.png")
