# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Repeat steady CFD2 on the same adapted mesh in a single Slurm allocation."""

import argparse
import csv
import hashlib
import json
import math
import os
import re
import shlex
import struct
import subprocess
import time
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

ARCHIVE = "b5db131381c3bf2a86416fe6e05aff8e70aab7b60f926f64ea006b00b722984c"
NAMES = ("inlet", "outlet", "wall1", "wall2")
RESULTS = ("drag_N_m", "lift_N_m", "delta_p_Pa")


def frozen_mesh(geometry):
    """Recover the four external markers from the fixed channel geometry."""
    n = int.from_bytes(geometry[644:648], "little")
    if n != 22156 or geometry[564:575] != b"coordinates":
        raise ValueError("Expected the fine grid in EnSight Gold format")
    offset = 648 + n * 12
    x, y = [struct.unpack_from(f"<{n}f", geometry, 648 + 4*n*i) for i in range(2)]
    cells = list(struct.iter_unpack("<3i", geometry[offset + 84:]))
    if geometry[offset:offset+5] != b"tria3" or len(cells) != 42360:
        raise ValueError("Unexpected triangle data")
    counts = Counter(tuple(sorted(edge)) for i, j, k in cells for edge in ((i, j), (j, k), (k, i)))
    if set(counts.values()) != {1, 2} or len(counts) != n + len(cells):
        raise ValueError("Expected a channel with one interior obstacle")

    def snap(a, values):
        return next((v for v in values if abs(a - v) < 5e-8), a)

    # Restore the wall, tip and probe coordinates from the single-precision export.
    boundary = [edge for edge, count in counts.items() if count == 1]
    nodes = {i for edge in boundary for i in edge}
    points = [(snap(a, (0.15, 0.6)), snap(b, (0.19, 0.2, 0.21, 0.41))) if i in nodes else (a, b)
              for i, (a, b) in enumerate(zip(x, y), 1)]
    lines = []
    for i, j in boundary:
        (a, b), (c, d) = points[i-1], points[j-1]
        if a == c == 0:
            tag = 1
        elif a == c == 2.5:
            tag = 2
        elif b == d and b in (0, 0.41):
            tag = 3
        elif 0.149 <= min(a, c) <= max(a, c) <= 0.601 and 0.149 <= min(b, d) <= max(b, d) <= 0.251:
            tag = 4
        else:
            raise ValueError("Unexpected boundary edge")
        lines.append(f"1 2 {tag} {tag} {i} {j}")
    for i, j, k in cells:
        (a, b), (c, d), (e, f) = (points[t-1] for t in (i, j, k))
        det = (c-a)*(f-b) - (d-b)*(e-a)
        if det == 0:
            raise ValueError("Degenerate triangle")
        if det < 0:
            j, k = k, j
        lines.append(f"2 2 5 5 {i} {j} {k}")
    return "\n".join([
        "$MeshFormat", "2.2 0 8", "$EndMeshFormat", "$PhysicalNames", "5",
        *(f'1 {i} "{name}"' for i, name in enumerate(NAMES, 1)), '2 5 "Fluid"',
        "$EndPhysicalNames", "$Nodes", str(n),
        *(f"{i} {a:.17g} {b:.17g} 0" for i, (a, b) in enumerate(points, 1)),
        "$EndNodes", "$Elements", str(len(lines)),
        *(f"{i} {line}" for i, line in enumerate(lines, 1)), "$EndElements", "",
    ])


def measures(row):
    return (-float(row["drag_wall2"]), -float(row["lift_wall2"]),
            float(row["Points_pointB_field_pressure"]) - float(row["Points_pointA_field_pressure"]))


def prepare(archive, directory):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE:
        raise ValueError("Expected the verified CFD2 fine archive")
    directory.mkdir()
    with ZipFile(archive) as source:
        prefix = "v0.112.0/fluid/turek-cfd2-fine/"
        mesh = frozen_mesh(source.read("fluid.exports/Export.geo"))
        (directory / "fixed.msh").write_text(mesh)
        cfg = source.read(prefix + "cfd2.cfg").decode()
        model = json.loads(source.read(prefix + "cfd2.json"))
        # Partition the single-domain export across the active MPI ranks on import.
        model["Meshes"]["fluid"]["Import"] = {"filename": "$cfgdir/fixed.msh", "partition": True}
        cfg = cfg.replace("json.filename=$cfgdir/cfd3_meshadapt.json\n", "")
        (directory / "cfd2.json").write_text(json.dumps(model, indent=2))
        (directory / "cfd2.cfg").write_text(cfg)
        # fpp checks the original study before we substitute the fixed mesh and task count.
        originals = directory / "fluid/turek-cfd2-fine"
        originals.mkdir(parents=True)
        for name in ("cfd2.cfg", "cfd2.json", "cfd3_meshadapt.json", "cfd.geo"):
            (originals / name).write_bytes(source.read(prefix + name))
        (directory / "catalog.json").write_bytes(source.read("v0.112.0/catalog.json"))
        rows = source.read("fluid.measures/values.csv").decode().splitlines()
        original, = csv.DictReader(rows)
    print("Fixed mesh SHA-256", hashlib.sha256(mesh.encode()).hexdigest(), flush=True)
    return measures(original)


def launcher(inputs):
    args = ["fpp", "run", "fluid", "turek-cfd2-fine", "--catalog", str(inputs / "catalog.json"),
            "--runtime", "native", "--profile", "noble", "--slurm", "srun", "--dry-run"]
    preview = subprocess.check_output(args, text=True)
    step, = [shlex.split(line) for line in preview.splitlines() if line.startswith("srun ")]
    binary = step[step.index("--config-file")-1]
    if step[:3] != ["srun", "--nodes=1", "--ntasks=1"] or Path(binary).name != "feelpp_toolbox_fluid":
        raise ValueError("Check the installed fpp launcher")
    return binary


def measure(binary, inputs, dest, n, reference):
    dest.mkdir()
    cmd = ["srun", "--nodes=1", f"--ntasks={n}", "--cpus-per-task=1", "--exact", "--cpu-bind=cores",
           f"--chdir={dest}", binary, "--config-file", str(inputs / "cfd2.cfg"), "--directory", str(dest)]
    log = dest / "step.log"
    with log.open("w") as stream:
        start = time.monotonic()
        subprocess.run(cmd, check=True, stdout=stream, stderr=subprocess.STDOUT)
        elapsed = time.monotonic() - start
    return checked_result(dest, n, reference, elapsed)


def checked_result(dest, n, reference, elapsed):
    """Reject duplicate or under-partitioned grids even when point probes agree."""
    folder = dest / f"np_{n}"
    with (folder / "fluid.measures/values.csv").open() as stream:
        row, = csv.DictReader(stream)
    actual = measures(row)
    if any(not math.isclose(x, y, rel_tol=1e-4) for x, y in zip(actual, reference)):
        raise ValueError("The fixed mesh failed to reproduce the adapted reference")
    info = json.loads((folder / "journal.json").read_text())
    mesh = info["Mesh"]["fluid"]
    ranks = info["Toolboxes"]["fluid"]["Environment"]["number of processus"]
    if ranks != n or mesh["n_partition"] != n:
        raise ValueError("Unexpected MPI size or partition count")
    if mesh["n_elements"] != 42360 or mesh["n_points"] != 22156:
        raise ValueError("Wrong mesh")
    dofs = {obj["doftable"]["nDof"] for obj in info["FunctionSpace"].values()}
    if not {22156, 173344}.issubset(dofs):
        raise ValueError("Wrong function spaces")
    solver = info["Toolboxes"]["fluid"]["Algebraic Solver"]
    if (solver["PC"]["mat-solver-package"] != "mumps" or solver["PC"]["type"] != "lu"
            or solver["KSP"]["type"] != "preonly"):
        raise ValueError("Different factorization")
    text = (dest / "step.log").read_text()
    steps = re.findall(r"#(\d+) SNES Residual norm (\S+)", text)
    if not steps or not 0 <= float(steps[-1][1]) < 1e-8 or "DIVERGED" in text:
        raise ValueError("Check the last Newton residual")
    return [f"{elapsed:.6f}", *steps[-1], *actual]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path, help="New directory for inputs, logs and measurements")
    parser.add_argument("--ranks", nargs="+", type=int, default=[1, 2, 4, 8, 16])
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    limit = int(os.environ.get("SLURM_NTASKS", "0"))
    if (min(args.ranks) < 1 or max(args.ranks) > limit or args.repeats < 1
            or int(os.environ.get("SLURM_JOB_NUM_NODES", "1")) != 1):
        parser.error("Use a single-node Slurm allocation with enough tasks")
    for var in ["OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "BLIS_NUM_THREADS"]:
        os.environ[var] = "1"
    output = args.output.resolve()
    output.mkdir()
    inputs = output / "inputs"
    reference = prepare(args.archive, inputs)
    binary = launcher(inputs)
    with (output / "scaling.csv").open("x", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["repeat", "ranks", "seconds", "newton_steps", "residual", *RESULTS])
        for r in range(1, args.repeats + 1):
            order = args.ranks if r % 2 else args.ranks[::-1]
            for n in order:
                row = measure(binary, inputs, output / f"run-{r}-{n}", n, reference)
                print(r, n, *row, flush=True)
                writer.writerow([r, n, *row])
                stream.flush()


if __name__ == "__main__":
    main()
