# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Read the fixed 2D EnSight Gold exports and package actual samples for VTK.js."""

import csv
import json
from itertools import pairwise
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np


def mesh(folder):
    """Single-part binary Export.geo, with one-based tria3 connectivity."""
    data = (folder / "Export.geo").read_bytes()
    if not (data.startswith(b"C Binary") and data[564:575] == b"coordinates"):
        raise ValueError("Expected fixed EnSight Gold mesh")
    n = int.from_bytes(data[644:648], "little")
    xyz = np.frombuffer(data, "<f4", 3*n, 648).reshape(3, n).T
    offset = 648 + n*12
    if data[offset:offset+5] != b"tria3" or not np.isfinite(xyz).all() or xyz[:, 2].any():
        raise ValueError("Expected finite planar triangles")
    cells = int.from_bytes(data[offset+80:offset+84], "little")
    tri = np.frombuffer(data, "<i4", offset=offset+84).reshape(cells, 3) - 1
    if tri.min() < 0 or tri.max() >= n:
        raise ValueError("Invalid vertex index")
    return xyz, tri


def array(folder, name, frame, count):
    data = (folder / f"Export.fluid.{name}.{frame:04}").read_bytes()
    values = np.frombuffer(data, "<f4", offset=244)
    if data[164:175] != b"coordinates" or len(values) != count or not np.isfinite(values).all():
        raise ValueError(f"Invalid {name} field at frame {frame}")
    return values


def read_run(root):
    """Match saved fields to the full measurement history or a complete export."""
    folder = root / "fluid.exports"
    xyz, tri = mesh(folder)
    n = len(xyz)
    case = (folder / "Export.case").read_text()
    times = [float(t) for t in case.split("time values:", 1)[1].split()]
    with (root / "fluid.measures/values.csv").open(newline="") as stream:
        samples = list(csv.DictReader(stream))
    data = []
    if not times or not samples or any(a >= b for a, b in pairwise(times)):
        raise ValueError("Expected strictly increasing export times")
    if "time" in samples[0]:
        stamps = [float(row["time"]) for row in samples]
        if not np.isfinite(stamps).all() or any(b <= a for a, b in pairwise(stamps)):
            raise ValueError("Invalid measurement times")
        # A compact EnSight archive can retain the final cycles only.
        index = {round(t, 7): row for t, row in zip(stamps, samples, strict=True)}
        if len(index) != len(samples) or any(round(t, 7) not in index for t in times):
            raise ValueError("Missing or ambiguous measurement time")
        samples = [index[round(t, 7)] for t in times]
    for frame, (t, row) in enumerate(zip(times, samples, strict=True), 1):
        if abs(float(row.get("time", 0)) - t) > 1e-7:
            raise ValueError("Measurement and field times differ")
        u, v, _ = array(folder, "velocity.vec", frame, 3*n).reshape(3, n)
        p = array(folder, "pressure.scl", frame, n)
        dp = float(row["Points_pointB_field_pressure"]) - float(row["Points_pointA_field_pressure"])
        data.append((t, -float(row["drag_wall2"]), -float(row["lift_wall2"]), dp, u, v, p))
    return xyz, tri, data


def package(run, out):
    """Store one mesh, velocity components and pressure, without time interpolation."""
    xyz, tri, data = run
    limits = {}
    for key, transform in [("Speed", lambda u, v, p: np.hypot(u, v)),
                           ("Horizontal velocity", lambda u, v, p: u),
                           ("Pressure", lambda u, v, p: p)]:
        extrema = [transform(*row[4:]) for row in data]
        limits[key] = [float(min(x.min() for x in extrema)), float(max(x.max() for x in extrema))]
    limits["Speed"][0] = 0.0
    meta = {"limits": limits, "samples": [row[:4] for row in data],
            "states": len(data), "cells": len(tri), "nodes": len(xyz), "dim": 2}
    with ZipFile(out, "w") as archive:
        def save(key, payload):
            archive.writestr(ZipInfo(key), payload, compress_type=ZIP_DEFLATED)

        save("meta.json", json.dumps(meta, allow_nan=False).encode())
        save("points", xyz.astype("<f4").tobytes())
        save("triangles", np.column_stack((np.full(len(tri), 3), tri)).astype("<u4").tobytes())
        for i, row in enumerate(data):
            save(str(i), np.array(row[4:], dtype="<f4").tobytes())


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="directory with fluid.exports and fluid.measures")
    parser.add_argument("output", type=Path, help="viewer ZIP")
    parser.add_argument("--from-time", type=float, help="first time in seconds to include")
    args = parser.parse_args()
    xyz, tri, frames = read_run(args.run)
    if args.from_time is not None:
        frames = [row for row in frames if row[0] >= args.from_time]
        if not frames:
            parser.error("No saved fields in this time window")
    package((xyz, tri, frames), args.output)
