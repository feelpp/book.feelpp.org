# SPDX-FileContributor: Christophe Prud'homme <christophe.prudhomme@feelpp.org>
#
# SPDX-FileCopyrightText: 2026 University of Strasbourg
#
# SPDX-License-Identifier: GPL-3.0-only

"""Render a side view of the Solid beam once, then check it offline in Antora CI."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

SCRIPT = Path(__file__).resolve()
RECIPE = SCRIPT.with_suffix(".json")
VIEW = SCRIPT.with_name("cantilever-view.json")
LOCK = SCRIPT.with_name("cantilever.lock.json")
ROOT = SCRIPT.parents[2]


def digest(content: bytes) -> str:
    """Return a SHA-256 digest suitable for the reference manifest."""
    return hashlib.sha256(content).hexdigest()


def fingerprint(png: Path) -> dict:
    """Bind the public inputs, wrapper and image without importing the optional generator."""
    return {p.name: digest(p.read_bytes()) for p in (SCRIPT, RECIPE, VIEW, png)}


def download(file_id: str | None, archive: Path) -> None:
    """Fetch one public Girder file only for a requested refresh."""
    if not file_id or not re.fullmatch(r"[a-f0-9]{24}", file_id):
        raise ValueError("No published Girder file ID. Use --archive with the verified ZIP.")
    url = f"https://girder.math.unistra.fr/api/v1/file/{file_id}/download"
    with urlopen(url, timeout=60) as response:
        archive.write_bytes(response.read())


def reproduce(archive: Path, recipe: dict, output: Path) -> None:
    """Check the input and reproduce the locked image with the shared plotting package."""
    if digest(archive.read_bytes()) != recipe["sha256"]:
        raise ValueError("Archive SHA-256 does not match the reviewed dataset.")
    from feelpp.results import open_case
    from feelpp.results.beam import beam_section, plot_beam

    style = json.loads(VIEW.read_bytes())
    if recipe["view"]["plane"] != "z=0":
        raise ValueError("Expected the z=0 side of the beam.")
    with open_case(archive) as case:
        section = beam_section(
            case, displacement=style["displacement"], stress=style["stress"], z_m=0.0
        )
    mesh = section.displacement.mesh
    values = recipe["values"]
    if (len(mesh.coordinates[0]), len(mesh.cells)) != (values["nodes"], values["tetrahedra"]):
        raise ValueError("Unexpected beam mesh size.")
    for name, actual, expected in (
        ("end area", section.end_area_m2, 0.02),
        ("mean vertical displacement", section.tip_mean_y_m, values["tip_mean_y_m"]),
        ("peak stress", section.peak_pa, values["von_mises_max_Pa"]),
    ):
        if not math.isclose(actual, expected, rel_tol=1e-6):
            raise ValueError(f"Unexpected {name} on the reference beam.")
    plot_beam(
        section, style, output,
        factor=recipe["view"]["deformation_scale"], release=recipe["feelpp"],
    )


def main() -> None:
    """Check the committed image offline or regenerate it from a pinned reference."""
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--check", action="store_true", help="check the PNG offline")
    source.add_argument("--archive", type=Path, help="local reference ZIP")
    source.add_argument("--girder", action="store_true", help="use the public file ID")
    args = parser.parse_args()
    recipe = json.loads(RECIPE.read_text(encoding="utf-8"))
    locked = json.loads(LOCK.read_bytes())
    png = ROOT / recipe["image"]
    if args.check:
        if not png.is_file() or locked != fingerprint(png):
            parser.error("Stale or missing cantilever figure. Regenerate from the pinned ZIP.")
        print("Verified the beam figure, archived recipe, view and local script.")
        return

    with TemporaryDirectory() as name:
        work = Path(name)
        archive = args.archive or work / "data.zip"
        if args.girder:
            download(recipe["girder_file_id"], archive)
        rendered = work / "view.png"
        reproduce(archive, recipe, rendered)
        image = rendered.read_bytes()
    if digest(image) != recipe["render"]["png_sha256"]:
        parser.error("Rendering differs from the published PNG. Check the pinned environment.")
    png.parent.mkdir(parents=True, exist_ok=True)
    png.write_bytes(image)
    print(recipe["image"], digest(image))


if __name__ == "__main__":
    main()
