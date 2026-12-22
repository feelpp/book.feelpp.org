# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Report median Slurm step time, spread, speedup and active core cost."""

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path
from statistics import median


def summary(filename):
    groups = defaultdict(dict)
    with filename.open(newline="") as stream:
        for row in csv.DictReader(stream):
            n, repeat = int(row["ranks"]), int(row["repeat"])
            seconds = float(row["seconds"])
            if n < 1 or not 0 < seconds < math.inf or repeat in groups[n]:
                raise ValueError("Check rank count, repeat number and elapsed time")
            if int(row["newton_steps"]) != 7 or not 0 <= float(row["residual"]) < 1e-8:
                raise ValueError("Check the nonlinear solve")
            groups[n][repeat] = seconds
    if 1 not in groups or any(set(g) != set(groups[1]) for g in groups.values()):
        raise ValueError("Every rank count needs the same repeats as the one-rank baseline")
    one = median(groups[1].values())
    for n, times in sorted(groups.items()):
        t = median(times.values())
        yield n, t, min(times.values()), max(times.values()), one/t, 100*one/(n*t), n*t/60


def plot(rows, output):
    import matplotlib.pyplot as plt
    import numpy as np
    from plot import GRID, MUTED, NAVY, ORANGE, TEAL, save

    ranks, times, low, high, speeds, _efficiency, _cost = zip(*rows)
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 4.2), constrained_layout=True)
    for ax, title in zip(axes, ("Elapsed time (s)", "Speedup relative to one rank")):
        ax.set_title(title, fontsize=12, loc="left")
        ax.set_xscale("log", base=2)
        ax.set_xticks(ranks, labels=[str(n) for n in ranks])
        ax.set_xlabel("MPI ranks")
        ax.grid(axis="y", color=GRID)
        ax.set_axisbelow(True)
        ax.margins(x=.12)
    axes[0].plot(ranks, times, "o-", color=TEAL, lw=2)
    axes[0].vlines(ranks, low, high, color=NAVY, lw=1.5)
    axes[0].plot(ranks, low, "_", color=NAVY, ms=8)
    axes[0].plot(ranks, high, "_", color=NAVY, ms=8)
    axes[0].set_ylim(0, 1.18 * max(high))
    ideal = np.geomspace(ranks[0], ranks[-1], 200)
    axes[1].plot(ideal, ideal, "--", color=MUTED, label="Ideal")
    axes[1].plot(ranks, speeds, "o-", color=ORANGE, lw=2, label="Measured")
    axes[1].set_ylim(bottom=0)
    axes[1].legend(frameon=False, loc="upper left")
    for n, t, upper, gain in zip(ranks, times, high, speeds):
        axes[0].annotate(f"{t:.1f}", (n, upper), ha="center", textcoords="offset points",
                         xytext=(9 if n in (2, 4) else 0, 11), color=TEAL, fontsize=10)
        axes[1].annotate(f"{gain:.2f}×", (n, gain), ha="center", textcoords="offset points",
                         xytext=(-8, 15) if n in (2, 4) else (0, 10), color=ORANGE, fontsize=10,
                         bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.8})
    save(fig, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--plot", type=Path)
    args = parser.parse_args()
    measured = list(summary(args.data))
    print("ranks,median_s,min_s,max_s,speedup,efficiency_pct,active_core_min")
    for result in measured:
        print(result[0], *(f"{v:.3f}" for v in result[1:]), sep=",")
    if args.plot:
        plot(measured, args.plot)
