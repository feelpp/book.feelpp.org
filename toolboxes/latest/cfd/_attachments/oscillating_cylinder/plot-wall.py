# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Rebuild both wall figures from check-wall.py, its CSV and its reference meshes."""

import csv
import json
import runpy
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import PolyCollection

NAVY = "#15334d"
TEAL = "#006c73"
COLORS = ("#165796", "#007568", "#ad460a")


def resolutions(meshes, series):
    """Project the actual triangles, drawing the far side of the open wall first."""
    fig, axes = plt.subplots(1, len(meshes), figsize=(10, 4.1))
    fig.subplots_adjust(left=0.01, right=0.99, bottom=0, top=1, wspace=0.04)
    elevation = np.radians(24)
    for ax, mesh, rows, ink in zip(axes, meshes, series, COLORS):
        x, y, z = np.reshape(mesh["points"], (-1, 3)).T
        faces = np.reshape(mesh["polys"], (-1, 4))[:, 1:]
        projected = np.column_stack((y, z * np.cos(elevation) - x * np.sin(elevation)))
        depth = x[faces].mean(axis=1)
        order = depth.argsort()
        shade = np.clip(depth[order] / max(x), 0, 1)[:, None]
        rgb = np.where(depth[order, None] < 0, [0.77, 0.88, 0.92],
                       [0.17, 0.57, 0.62] + shade * [0.26, 0.31, 0.20])
        ax.add_collection(PolyCollection(
            projected[faces[order]], facecolors=rgb, edgecolors="#173e54",
            linewidths=0.5 * (16 / mesh["sectors"]) ** 0.5,
        ))
        ax.set(xlim=(-0.137, 0.137), ylim=(-0.081, 0.27), aspect="equal")
        ax.axis("off")
        ax.text(0, 0.24, f"{len(faces):,} triangles", ha="center", weight="bold", color=ink)
        gap = 1000 * max(row["max_chord_gap_m"] for row in rows)
        ax.text(0, -0.067, f"{gap:.3f} mm gap", ha="center")
    return fig


def history(meshes, series, model):
    """Overlay the reference displacement and triangle angles on the sampled traces."""
    fig, (motion, angle) = plt.subplots(2, 1, figsize=(10, 5.9), sharex=True)
    fig.subplots_adjust(left=0.104, right=0.835, top=0.9, bottom=0.16, hspace=0.51)
    t = np.array([row["time_s"] for row in series[0]]) * 1000
    fine = np.linspace(t[0], t[-1], 501)
    ref = 1000 * model["AMPLITUDE"] * np.sin(2 * np.pi * model["FREQUENCY"] * fine / 1000)
    for ax, title in ((motion, "Signed displacement (mm)"), (angle, "Minimum angle (°)")):
        ax.set_title(title, loc="left", size=15, weight="bold")
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=7, labelsize=12)
        ax.grid(axis="x", color="#dce6ec")
        ax.axvspan(t[0], t[model["STEPS"]], color="#f0f7fa")
        ax.set_xlim(t[0] - 1, t[-1] + 1)
    motion.axhline(0, color="#bbccd8")
    motion.plot(fine, ref, color=TEAL, lw=2, label="Exact")
    motion.plot(t, [1000 * row["delta_y_m"] for row in series[0]], "o",
                color=TEAL, mfc="white", ms=4, label="Samples")
    motion.set(ylim=(-229, 229), yticks=[-200, 0, 200])
    motion.legend(frameon=False, loc="center left", bbox_to_anchor=(0.99, 0.5), fontsize=11)
    for mesh, rows, ink, marker in zip(meshes, series, COLORS, "os^"):
        chord = 2 * model["RADIUS"] * np.sin(np.pi / mesh["sectors"])
        dz = model["HEIGHT"] / mesh["layers"]
        exact = np.degrees(np.arctan(min(chord / dz, dz / chord)))
        angle.hlines(exact, t[0], t[-1], color=ink, lw=1.6)
        angle.plot(t, [row["min_angle_deg"] for row in rows], marker,
                   color=ink, mfc="white", ms=3.5)
        angle.text(103, exact, f'{mesh["sectors"]} × {mesh["layers"]}',
                   va="center", color=ink, weight="bold", size=12)
    angle.set(ylim=(44.26, 44.484), yticks=[44.3, 44.4, 44.46], xticks=np.arange(0, 101, 12.5))
    angle.xaxis.set_major_formatter("{x:g}")
    angle.set_xlabel("Time (ms)", labelpad=10)
    return fig


def main():
    here = Path(__file__).resolve().parent
    model = runpy.run_path(str(here / "check-wall.py"))
    meshes = json.loads((here / "wall-meshes.json").read_text())
    with (here / "wall-quality.csv").open(newline="") as stream:
        records = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(stream)]
    series = [[r for r in records if r["sectors"] == m["sectors"]] for m in meshes]
    plt.rcParams.update({
        "font.size": 14, "text.color": NAVY, "axes.labelcolor": NAVY,
        "xtick.color": NAVY, "ytick.color": NAVY,
    })
    resolutions(meshes, series).savefig("wall-meshes.png", dpi=180)
    history(meshes, series, model).savefig("wall-history.png", dpi=180)


if __name__ == "__main__":
    main()
