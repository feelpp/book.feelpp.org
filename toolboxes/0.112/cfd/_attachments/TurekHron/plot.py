# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Rebuild figures from a verified EnSight export and published tables, offline."""
import argparse
import csv
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import matplotlib.tri as mtri
import numpy as np
from fields import read_run
from matplotlib.colors import LinearSegmentedColormap

NAVY = "#132f49"
TEAL = "#007d78"
ORANGE = "#b14417"
MUTED = "#45647a"
GRID = "#dce6ec"
SCALE = ["#23134d", "#254996", "#067f9b", "#29b89d", "#a9db74", "#ffe063"]
NAMES = {"turekHron2006": "Turek & Hron", "caccia2021": "Caccia & Masarati",
         "zhang2026": "Zhang et al."}
mpl.rcParams.update({"font.family": "DejaVu Sans", "text.color": NAVY,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.labelcolor": NAVY,
                     "axes.edgecolor": GRID, "axes.spines.top": False, "axes.spines.right": False,
                     "font.size": 11, "axes.titleweight": "bold", "axes.titlecolor": NAVY})


def save(fig, path):
    fig.savefig(path, dpi=175, bbox_inches="tight", pad_inches=0.15, facecolor="white")
    plt.close(fig)


def fields(run, out, case):
    xyz, tri, data = run
    x, y = xyz[:, 0], xyz[:, 1]
    grid = mtri.Triangulation(x, y, tri)
    t, _, _, _, u, v, p = data[-1]
    variables = [("Speed", np.hypot(u, v), "m/s"), ("Pressure", p, "Pa")]
    fig, axes = plt.subplots(2, 1, figsize=(9.2, 6.7))
    fig.subplots_adjust(hspace=0.33)
    for ax, (name, values, units) in zip(axes, variables, strict=True):
        colors = LinearSegmentedColormap.from_list("ocean", SCALE)
        lower = 0 if name == "Speed" else values.min()
        mesh = ax.tripcolor(grid, values, shading="gouraud", cmap=colors, vmin=lower)
        ax.set_aspect("equal")
        ax.set_xlim(0, 1.24)
        ax.set_ylim(0, 0.41)
        ax.set_xticks(np.arange(0, 1.21, 0.2))
        ax.set_yticks([0, 0.2, 0.41])
        ax.set_ylabel("y (m)")
        ax.set_title(f"{name}  ({units})", loc="left", pad=10)
        state = f"{t:g} s" if len(data) > 1 else "steady"
        ax.text(1, 1.065, f"{case}   /   {state}", ha="right", color=MUTED, transform=ax.transAxes)
        cax = ax.inset_axes([1.035, 0.02, 0.027, 0.96])
        bar = fig.colorbar(mesh, cax=cax, ticks=np.linspace(lower, values.max(), 5))
        bar.set_ticklabels([f"{z:.3g}" for z in bar.get_ticks()])
        if name == "Speed":
            # Use only the exported triangles. The obstacle contains no fluid.
            idx = np.linspace(0, 1.24, 340)
            yy = np.linspace(0, 0.41, 118)
            xx, yy2 = np.meshgrid(idx, yy)
            vx, vy = (mtri.LinearTriInterpolator(grid, a)(xx, yy2) for a in (u, v))
            ax.streamplot(idx, yy, vx, vy, density=(1.35, 0.56), color=(1, 1, 1, 0.65),
                          linewidth=0.74, arrowsize=0.68, broken_streamlines=False)
        else:
            for label, x0, dx in (("B", 0.15, -13), ("A", 0.60, 14)):
                ax.plot(x0, 0.20, "o", ms=6, color="white", mec=NAVY)
                ax.annotate(label, (x0, 0.20), (dx, 12), textcoords="offset points",
                            ha="center", color=NAVY, weight="bold",
                            bbox={"boxstyle": "round,pad=.15", "fc": "white", "ec": "none"})
    axes[-1].set_xlabel("x (m)")
    save(fig, out)


def startup(run, out):
    t, drag, lift, dp = np.asarray([row[:4] for row in run[-1]]).T
    fig, axes = plt.subplots(3, 1, figsize=(8.6, 6.0), sharex=True, constrained_layout=True)
    for ax, values, label, color in zip(axes, (drag, lift, dp),
                                        ("Drag (N/m)", "Lift (N/m)", "Pressure B − A (Pa)"),
                                        (TEAL, ORANGE, "#395ba1"), strict=True):
        ax.set_title(label, loc="left", fontsize=12)
        ax.grid(axis="y", color=GRID)
        ax.set_axisbelow(True)
        ax.plot(t, values, "-o", lw=2.2, color=color, ms=5.5, mec="white")
        ax.set_xlim(0, t[-1])
        ax.margins(y=0.13)
        ax.text(1, 1.08, f"{values[-1]:.5g} at {t[-1]:g} s", transform=ax.transAxes,
                color=color, ha="right", weight="bold")
    axes[-1].set_xlabel("Time (s)")
    save(fig, out)


def published(case):
    with Path(__file__).with_name("literature.csv").open(newline="") as stream:
        return [r for r in csv.DictReader(stream) if r["case"] == case]


def compare(case, out, measured):
    rows = published(case)
    labels = [NAMES[r["source"]] + ("  ·  " + r["mesh"] if i else "") for i, r in enumerate(rows)]
    labels.extend(measured)
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(8.6, 1.55 + 0.43*len(labels)))
    fig.subplots_adjust(left=0.32, right=0.97, bottom=0.18, top=0.83, wspace=0.17)
    for j, ax in enumerate(axes):
        component = ["drag", "lift"][j]
        values = [float(r[component + "_N_per_m"]) for r in rows] + [v[j] for v in measured.values()]
        errors = 100 * (np.array(values) / values[0] - 1)
        radius = max(0.2, np.ceil(abs(errors).max() * 12) / 10)
        ax.set_xlim(-radius, radius)
        ax.set_ylim(len(labels)-0.5, -0.5)
        ax.set_yticks(range(len(labels)), labels)
        ax.set_title(component.capitalize() + " deviation (%)", fontsize=12)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0, pad=10)
        ax.grid(axis="y", color=GRID)
        ax.axvline(0, color=MUTED, lw=1.2, ls="--")
        for i, error in enumerate(errors):
            color = TEAL if i >= len(rows) else (NAVY if i == 0 else ORANGE)
            ax.plot(error, i, "D" if i >= len(rows) else "o", color=color, ms=7, zorder=4)
    save(fig, out)


def wake(case, meshes, out):
    """Interpolate the exported P1 vertex data on the same vertical line."""
    heights = np.linspace(0, 0.41, 411)
    columns = [heights]
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(8.5, 4.3), constrained_layout=True)
    axes[0].set_ylabel("y (m)")
    for ax, title in zip(axes, ("Horizontal velocity (m/s)", "Pressure (Pa)"), strict=True):
        ax.set_title(title, fontsize=12)
        ax.set_ylim(0, 0.41)
        ax.set_yticks([0, .1, .2, .3, .41])
        ax.grid(color=GRID, lw=0.7)
        ax.axhspan(.19, .21, color="#eaeff3", zorder=-3)
    for (key, (xyz, tri, data)), color, style in zip(meshes.items(), (TEAL, ORANGE),
                                                    ("-", "--"), strict=True):
        grid = mtri.Triangulation(*xyz[:, :2].T, triangles=tri)
        for ax, field in zip(axes, (data[-1][4], data[-1][6]), strict=True):
            probe = mtri.LinearTriInterpolator(grid, field)
            # Use the exact exported wall ordinates for the endpoints.
            h = np.clip(heights, xyz[:, 1].min(), xyz[:, 1].max())
            v = probe(np.full_like(h, 0.65), h)
            if np.ma.getmaskarray(v).any() or not np.isfinite(v).all():
                raise ValueError(f"{key} misses the probe line")
            columns.append(v)
            ax.plot(v, heights, style, color=color, label=f"{len(tri):,} triangles", lw=2)
    axes[0].legend(loc="best", frameon=True, fontsize=9)
    save(fig, out / f"{case}-wake.png")
    np.savetxt(out / f"{case}-wake.csv", np.array(columns).T, fmt="%.10g", delimiter=",",
               header="y_m,u_base_m_s,p_base_Pa,u_fine_m_s,p_fine_Pa", comments="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["CFD1", "CFD2", "CFD3"])
    parser.add_argument("run", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--fine", type=Path, help="finer steady run at the same Reynolds number")
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    run = read_run(args.run)
    prefix = args.case.lower()
    fields(run, args.out / f"{prefix}-fields.png", args.case)
    if args.case == "CFD3" and run[-1][-1][0] <= 0.1:
        startup(run, args.out / "cfd3-history.png")
    elif args.case != "CFD3":
        meshes = {"Feel++": run}
        if args.fine:
            meshes["Feel++  ·  finer"] = read_run(args.fine)
            wake(prefix, meshes, args.out)
        compare(args.case, args.out / f"{prefix}-forces.png",
                {name: data[-1][-1][1:3] for name, data in meshes.items()})
