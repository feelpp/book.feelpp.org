# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Compare the two CFD3 force histories against the three published studies."""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from cycles import cycles, history, write_report
from matplotlib.ticker import MaxNLocator
from plot import GRID, MUTED, NAMES, NAVY, ORANGE, TEAL, published, save

SERIES = (("cfd3", 0.01, TEAL), ("cfd3-dt005", 0.005, ORANGE))


def traces(runs, out):
    """Preserve physical time on both traces, including relative phase drift."""
    fig, axes = plt.subplots(3, 1, figsize=(9.2, 6.7), constrained_layout=True)
    titles = ["Drag (N/m)", "Lift (N/m)", "Pressure B − A (Pa)"]
    for i, (axis, title) in enumerate(zip(axes, titles, strict=True)):
        axis.set_title(title, loc="left", fontsize=12)
        axis.grid(axis="y", color=GRID)
        axis.set_axisbelow(True)
        axis.axvspan(0, 2, color="#eaf1f6", lw=0)
        axis.set_xlim(0, 10)
        axis.set_xticks(np.arange(11))
        for values, _, dt, color in runs:
            axis.plot(values[:, 0], values[:, i + 1], lw=1.35 if dt == 0.01 else 1.0,
                      color=color, label=f"Δt = {dt:g} s")
    axes[0].text(0.1, 0.88, "Inlet ramp", transform=axes[0].transAxes, color=MUTED, ha="center")
    axes[0].legend(loc="lower right", ncol=2, fontsize=10)
    axes[-1].set_xlabel("Time (s)")
    save(fig, out / "cfd3-traces.png")


def closing_periods(runs, ref, out):
    """Show one cycle per trace with zero phase at the interpolated lift crossing."""
    fig, axes = plt.subplots(2, 1, figsize=(8.6, 5.7), constrained_layout=True)
    for i, (axis, field) in enumerate(zip(axes, ["drag", "lift"], strict=True)):
        axis.set_title(field.capitalize() + " (N/m)", loc="left", fontsize=12)
        mid, amplitude = (float(ref[field + key]) for key in ["_N_per_m", "_amplitude_N_per_m"])
        for sign in (-1, 1):
            axis.axhline(mid + sign * amplitude, ls="--", lw=1.3, color=MUTED,
                         label=None if sign == -1 else "Reference extrema")
        for values, stats, dt, color in runs:
            first, last = stats[-1]["start_s"], stats[-1]["end_s"]
            times = values[:, 0]
            t = np.r_[first, times[(times > first) & (times < last)], last]
            load = np.interp(t, times, values[:, i + 1])
            axis.plot((t - first) / (last - first), load, "o-" if dt == .01 else "s-",
                      markersize=4, markeredgecolor="white", markeredgewidth=.4,
                      lw=1.6, color=color, label=f"Δt = {dt:g} s")
        axis.set_xlim(0, 1)
        axis.set_xticks([0, .25, .5, .75, 1])
        axis.margins(y=.16)
        axis.grid(axis="x", color=GRID)
    axes[0].legend(loc="lower right", bbox_to_anchor=(1, 1.0), frameon=False, ncol=3, fontsize=9)
    axes[-1].set_xlabel("Fraction of the last complete lift cycle")
    save(fig, out / "cfd3-phase.png")


def published_comparison(runs, refs, out):
    labels = [NAMES[r["source"]] + ("  ·  " + r["mesh"] if i else "") for i, r in enumerate(refs)]
    labels += [f"Feel++  ·  {dt:g} s" for _, _, dt, _ in runs]
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(9, 4.65))
    fig.subplots_adjust(left=.30, right=.97, bottom=.14, top=.86, wspace=.28)
    for ax, key, title in zip(axes, ["lift_amplitude_N_per_m", "frequency_Hz"],
                              ["Lift amplitude (N/m)", "Frequency (Hz)"], strict=True):
        ax.set_title(title, fontsize=12)
        ax.set_yticks(range(len(labels)), labels)
        ax.set_ylim(len(labels)-.5, -.5)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0, pad=10)
        ax.grid(axis="y", color=GRID)
        ax.axvline(float(refs[0][key]), ls="--", color=MUTED, lw=1.2)
        for i, row in enumerate(refs):
            ax.plot(float(row[key]), i, "o", ms=7, color=NAVY if not i else MUTED)
        for j, (_, stats, _, color) in enumerate(runs):
            tail = [row[key] for row in stats[-5:]]
            ax.plot([min(tail), max(tail)], [len(refs)+j]*2, color=color, lw=2.5)
            ax.plot(tail[-1], len(refs)+j, "D", color=color, ms=7)
        ax.xaxis.set_major_locator(MaxNLocator(4))
        ax.margins(x=.12)
    save(fig, out / "cfd3-periodic.png")


def run(directory, out):
    out.mkdir(exist_ok=True, parents=True)
    runs = []
    for case, dt, color in SERIES:
        values = history(directory / f"{case}.csv")
        # The time loop adds dt to a floating-point clock and stops above 10 s.
        end = 9.995 if case == "cfd3-dt005" else 10.0
        if len(values) != round(end / dt) + 1 or abs(values[0][0]) > 1e-10 or abs(values[-1][0] - end) > 1e-8:
            raise ValueError(f"{case} must cover 0 to {end} seconds at {dt} s")
        stats = list(cycles(values))
        if len(stats) < 5:
            raise ValueError(f"Too few complete lift cycles in {case}")
        write_report(stats, out / f"{case}-cycles.csv")
        runs.append((np.asarray(values), stats, dt, color))
    refs = published("CFD3")
    traces(runs, out)
    closing_periods(runs, refs[0], out)
    published_comparison(runs, refs, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory containing cfd3.csv and cfd3-dt005.csv")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.directory, args.out)
