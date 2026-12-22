# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Compare exported line samples, measured probes and integrated fluxes with the series."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from radial import Radial


def plot(folders, target):
    model = Radial()
    radial = np.linspace(0, 1, 201)
    times = np.arange(41) / 40000
    rate = np.array([model.row(t)["uptake_pmol_s"] for t in times])
    ink = "#183144"
    with plt.rc_context(
        {
            "font.family": "DejaVu Sans",
            "font.size": 11,
            "text.color": ink,
            "axes.labelcolor": ink,
            "axes.edgecolor": "#9aaeBA",
            "xtick.color": ink,
            "ytick.color": ink,
        }
    ):
        fig, (a, b, c) = plt.subplots(3, 1, figsize=(6.3, 8.1), layout="constrained")
        for ax, title, xlabel in (
            (a, "A   Concentration at 1 ms (mM)", "Distance from membrane (µm)"),
            (b, "B   Probe minus reference at 0.5 µm (mM)", "Time (ms)"),
            (c, "C   Uptake over the full sphere (pmol/s)", "Time (ms)"),
        ):
            ax.set_title(title, fontsize=12, weight="bold", loc="left", color=ink)
            ax.set_xlabel(xlabel)
            ax.set_xlim(-0.02, 1.02)
            ax.set_xticks(np.arange(6) / 5)
            ax.spines[["top", "right"]].set_visible(False)
            ax.grid(axis="y", color="#dfE6EB", linewidth=0.8)
            ax.set_axisbelow(True)
        a.set_ylim(15, 107)
        a.set_yticks([20, 40, 60, 80, 100])
        a.axvline(0.5, color="#9ba8b5", ls="--", lw=1)
        a.text(0.51, 30, "probe", color="#546776", fontsize=10)
        a.plot(
            radial,
            model.concentration(50 + radial, 0.001),
            color=ink,
            lw=2.2,
            label="Radial series",
        )
        b.axhline(0, color=ink, lw=1)
        c.plot(times * 1000, rate, color=ink, lw=2.2)
        c.set_yticks([400, 800, 1200, 1600])
        styles = [("#c85518", "o"), ("#007d79", "s"), ("#614bb5", "^")]
        for folder, (color, symbol) in zip(folders, styles, strict=False):
            rows = np.genfromtxt(folder / "history.csv", delimiter=",", names=True)
            data = np.genfromtxt(folder / "profiles.csv", delimiter=",", names=True)
            line = data[np.isclose(data["time_s"], 0.001, rtol=0, atol=1e-14)]
            level = "Fine" if len(line) == 41 else "Coarse"
            dt = round(rows["time_s"][1] * 1e6)
            label = f"{level} · {dt} µs"
            args = {
                "color": color,
                "marker": symbol,
                "mfc": "white",
                "mew": 1,
                "ms": 4.5,
                "lw": 1.2,
            }
            a.plot(line["distance_um"], line["concentration_mM"], **args, label=label)
            b.plot(rows["time_s"] * 1000, rows["probe_mM"] - rows["exact_probe_mM"], **args)
            c.plot(rows["time_s"] * 1000, rows["uptake_pmol_s"], **args)
        if len(folders) == 1:
            c.plot(
                rows["time_s"] * 1000,
                np.where(rows["time_s"] > 0, rows["gradient_pmol_s"], np.nan),
                ls="--",
                lw=1.5,
                color="#255bb1",
                label="Gradient",
            )
        handles, labels = a.get_legend_handles_labels()
        c.legend(
            handles + c.get_legend_handles_labels()[0],
            labels + c.get_legend_handles_labels()[1],
            loc="upper right",
            frameon=False,
            ncol=2 if len(labels) > 2 else 1,
            fontsize=10,
            handlelength=2,
        )
        fig.savefig(target, dpi=180, metadata={"Software": "Matplotlib"})
        plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("folders", type=Path, nargs="+")
    args = parser.parse_args()
    if args.target.exists() or len(args.folders) > 3:
        parser.error("Choose a new target and at most three folders")
    plot(args.folders, args.target)
