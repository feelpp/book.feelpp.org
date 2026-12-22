# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Show four recorded CFD3 snapshots on a shared signed vorticity scale."""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.tri as mtri
import numpy as np
from cycles import cycles, history
from fields import read_run
from plot import MUTED, save


def curl(points, cells, u, v):
    """Compute dv/dx - du/dy, constant on each linear export triangle."""
    i, j, k = cells.T
    x, y = points[:, :2].astype(float).T
    u, v = u.astype(float), v.astype(float)
    dx1, dx2 = x[j] - x[i], x[k] - x[i]
    dy1, dy2 = y[j] - y[i], y[k] - y[i]
    det = dx1 * dy2 - dy1 * dx2
    if np.any(det == 0):
        raise ValueError("Degenerate triangle")
    dv_dx = ((v[j] - v[i]) * dy2 - (v[k] - v[i]) * dy1) / det
    du_dy = (dx1 * (u[k] - u[i]) - dx2 * (u[j] - u[i])) / det
    return dv_dx - du_dy


def snapshots(run, output):
    points, cells, frames = read_run(run)
    rows = list(cycles(history(run / "fluid.measures/values.csv")))
    first, last = rows[-1]["start_s"], rows[-1]["end_s"]
    if frames[0][0] > first or frames[-1][0] < last:
        raise ValueError("Missing fields for the last complete cycle")
    mesh = mtri.Triangulation(*points[:, :2].T, triangles=cells)
    fig, axes = plt.subplots(4, 1, figsize=(9.4, 8.6), sharex=True, constrained_layout=True)
    for i, ax in enumerate(axes):
        target = first + i * (last - first) / 4
        t, _, lift, _, u, v, _ = min(frames, key=lambda row: abs(row[0] - target))
        values = curl(points, cells, u, v)
        image = ax.tripcolor(mesh, facecolors=values, shading="flat",
                             cmap="RdBu_r", vmin=-60, vmax=60)
        ax.set_aspect("equal")
        ax.set_ylabel("y (m)")
        ax.set_yticks([0, .2, .41])
        ax.set_xticks(np.arange(0, 2.51, .25))
        ax.set_xlim(0, 2.5)
        ax.set_ylim(0, .41)
        ax.set_title(f"{t:.3f} s", loc="left", fontsize=12)
        ax.set_title(f"Lift   {lift:+.1f} N/m", loc="right", fontsize=11, color=MUTED)
    axes[-1].set_xlabel("x (m)")
    fig.colorbar(image, ax=axes, orientation="horizontal", fraction=.055, pad=.03,
                 aspect=38, extend="both", label="Vorticity (1/s)")
    save(fig, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    snapshots(args.run, args.output)
