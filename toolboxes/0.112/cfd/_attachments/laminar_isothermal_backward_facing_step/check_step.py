# SPDX-License-Identifier: GPL-3.0-only
"""Check or plot the backward-facing step tables offline.

Place matched.csv, mesh-study.csv, profiles.csv, comparison.csv and
reattachment.csv alongside this script. Run python3 check_step.py for
the numerical checks. Add --plot to write the three PNGs in the current
directory. The plots use Matplotlib 3.9.2.
"""

from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
MESHES = {
    "step-389-1-profile": "Base",
    "step-389-2-profile": "Fine",
    "step-389-adapt-a": "Adapted A",
    "step-389-adapt-b": "Adapted B",
    "step-1095-1-extended": "Base",
}


def table(name: str) -> list[dict[str, str]]:
    with (HERE / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def check(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def verify():
    """Reject ambiguous samples, missing velocities and mixed reference series."""
    reference = {r["sample"]: r for r in table("profiles.csv")}
    distinct = {key for key, r in reference.items() if r["status"] == "matched"}
    check(len(reference) == 134 and len(distinct) == 115, "Unexpected station count")
    mesh = {r["selector"]: r for r in table("mesh-study.csv")}
    check(set(mesh) == set(MESHES) - {"step-1095-1-extended"}, "Expected four meshes")
    seen = set()
    probes = defaultdict(list)
    for row in table("matched.csv"):
        key, point = row["selector"], row["sample"]
        check(point in distinct and (key, point) not in seen, point)
        seen.add((key, point))
        src = reference[point]
        for col in ("Re_D", "x_over_S", "y_m"):
            check(src[col] == row[col], point)
        check(src["x_over_S"] == src["x_over_S_Armaly"], point)
        check(abs(float(src["x_m"]) - 0.0049 * float(src["x_over_S"])) < 1e-10, point)
        check(row["measured_m_s"] == src["u_m_s"], point)
        check(key.startswith("step-" + row["Re_D"] + "-"), key)
        probes[key, row["x_over_S"]].append(
            (
                float(row["y_m"]) * 1000,
                float(row["measured_m_s"]),
                float(row["computed_m_s"]),
            )
        )
    check(len(seen) == 4 * 63 + 52, "Missing probe values")
    for key in MESHES:
        re = key.split("-")[1]
        check(
            {p for k, p in seen if k == key}
            == {p for p in distinct if reference[p]["Re_D"] == re},
            key,
        )
        for (selector, x), rows in probes.items():
            if selector != key:
                continue
            rows.sort()
            check(
                len({y for y, _, _ in rows}) == len(rows), f"Duplicate heights at {x}"
            )
            rms = math.sqrt(math.fsum((u - ref) ** 2 for _, ref, u in rows) / len(rows))
            if key in mesh:
                target = float(mesh[key][f"rms_x{x}_m_s"])
            else:
                target = {"7.04": 0.07397219393510286, "19.04": 0.06492830799428732}[x]
            check(abs(rms - target) < 1e-12, f"RMS mismatch for {key} at {x}")
    length = table("comparison.csv")
    references = {
        float(r["Re_S"]): r
        for r in table("reattachment.csv")
        if r["experiment"] == "Armaly et al."
    }
    check(len(length) == len(references) == 7, "Expected seven lengths")
    check(
        [float(r["Re_S"]) for r in length] == sorted(references),
        "Duplicated or missing reference",
    )
    for item in length:
        rs = float(item["Re_S"])
        original = references[rs]
        check(
            abs(rs * 10.4 / 4.9 - float(original["Re_D_for_step_geometry"])) < 1e-6,
            "Re conversion",
        )
        ref = float(original["x_r_over_S"])
        check(ref == float(item["reference_xr_S"]), "Reference mismatch")
        error = 100 * (float(item["computed_xr_S"]) / ref - 1)
        # The CSV rounds the reported lengths and errors independently.
        check(
            abs(error - float(item["signed_error_percent"])) < 8e-5,
            "Signed error mismatch",
        )
    print("115 distinct measurements, 304 probes, 14 RMS errors and 7 lengths checked.")
    return probes, length


def plot(probes, length):
    """Display matched heights only. Resolve small changes relative to the fine mesh."""
    import matplotlib.pyplot as plt

    navy, green, orange, blue = "#122e45", "#00786c", "#b64a19", "#3153a0"
    plt.rcParams.update(
        {
            "axes.spines.top": False,
            "axes.spines.right": False,
            "font.size": 10.5,
            "axes.titlecolor": navy,
            "axes.labelcolor": navy,
            "text.color": navy,
            "xtick.color": navy,
            "ytick.color": navy,
            "axes.edgecolor": "#9ea8b5",
        }
    )
    for re, stations in (("389", ("0", "5.41", "11.84")), ("1095", ("7.04", "19.04"))):
        fine = re == "389"
        fig, axes = plt.subplots(
            2,
            len(stations),
            figsize=(3.7 * len(stations), 6.85),
            sharey=True,
            height_ratios=[2.1, 1],
            layout="constrained",
        )
        fig.suptitle(
            r"Axial velocity   /   $Re_D = " + re + r"$", color=navy, weight="bold"
        )
        for i, x in enumerate(stations):
            main, diff = axes[:, i]
            key = "step-389-2-profile" if fine else "step-1095-1-extended"
            y, ref, sol = zip(*probes[key, x])
            for ax in main, diff:
                ax.grid(color="#e1e9ed", lw=0.8)
                ax.set_axisbelow(True)
                ax.axvline(0, color="#7590a0", lw=0.9)
                ax.set_ylim(-0.12, 10.3)
                if i == 0:
                    ax.set_ylabel("Height (mm)")
            main.scatter(
                ref,
                y,
                label="Armaly et al. (1983)",
                facecolors="none",
                edgecolors=navy,
                zorder=4,
                s=46,
                lw=1.35,
            )
            main.plot(
                sol,
                y,
                color=green,
                label="Feel++ · " + MESHES[key],
                lw=1.8,
                marker="s",
                ms=3,
                markeredgewidth=0,
            )
            main.set_xlim((-0.15, 0.9) if fine else (-0.4, 2.4))
            main.set_title(
                f"x/S = {x}   ·   x = {float(x) * 4.9:g} mm",
                weight="bold",
                fontsize=10.4,
            )
            main.set_xlabel("Axial velocity (m/s)")
            if fine:
                for k, color in zip(list(MESHES)[:4], [orange, green, blue, navy]):
                    if k == key:
                        continue
                    u = [(row[2] - s) * 1000 for row, s in zip(probes[k, x], sol)]
                    diff.plot(u, y, label=MESHES[k], color=color, lw=1.5)
                diff.set_xlabel("Difference from fine (mm/s)")
            else:
                diff.plot([a - b for a, b in zip(sol, ref)], y, color=orange, lw=1.6)
                diff.set_xlabel("Computed − measured (m/s)")
        axes[0, 0].legend(loc="lower right", framealpha=0.94, fontsize=8.5)
        if fine:
            axes[1, 0].legend(loc="best", fontsize=8)
        fig.supxlabel(
            "Armaly et al., JFM 127 (1983) · Manual transcription · Digitization uncertainty unknown",
            fontsize=9,
            color="#456475",
        )
        fig.savefig("profiles" + re + ".png", dpi=135, bbox_inches="tight")
        plt.close(fig)
    fig, axes = plt.subplots(
        2,
        1,
        figsize=(7.1, 5.25),
        sharex=True,
        height_ratios=[1.8, 1],
        layout="constrained",
    )
    x = [float(r["Re_S"]) for r in length]
    for ax in axes:
        ax.grid(color="#e1e9ed", lw=0.8)
        ax.set_axisbelow(True)
    axes[0].plot(
        x,
        [float(r["reference_xr_S"]) for r in length],
        ls="none",
        color=navy,
        marker="o",
        mfc="none",
        mew=1.5,
        ms=9,
        zorder=4,
        label="Armaly et al. (1983)",
    )
    axes[0].plot(
        x,
        [float(r["computed_xr_S"]) for r in length],
        color=green,
        marker="s",
        ms=5,
        lw=2,
        label="Feel++ · 8,800 triangles",
    )
    axes[0].set_ylabel("Reattachment length, $x_r/S$")
    axes[0].set_title("Primary reattachment on the floor", weight="bold")
    axes[0].legend(loc="upper left", frameon=False)
    errors = [float(r["signed_error_percent"]) for r in length]
    axes[1].bar(
        x, errors, width=10, color=[orange if delta < 0 else green for delta in errors]
    )
    axes[1].axhline(0, lw=0.8, color=navy)
    axes[1].set_ylabel("Relative error (%)")
    axes[1].set_xlabel("Step Reynolds number, $Re_S$")
    fig.supxlabel(
        "Armaly et al., Fig. 18(a) · Manual transcription · Digitization uncertainty unknown",
        fontsize=9,
        color="#456475",
    )
    fig.savefig("lengths.png", dpi=145, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plot", action="store_true")
    args = parser.parse_args()
    result = verify()
    if args.plot:
        plot(*result)
