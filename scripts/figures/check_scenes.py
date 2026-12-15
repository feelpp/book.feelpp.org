# SPDX-FileContributor: Christophe Prud'homme <christophe.prudhomme@feelpp.org>
#
# SPDX-FileCopyrightText: 2026 University of Strasbourg
#
# SPDX-License-Identifier: GPL-3.0-only

"""Verify the public surface scenes and their source archives on demand."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results.json"
SCENES = ROOT / "scenes.json"


def download_url(record: dict, kind: str) -> str:
    """Identify an immutable public file rather than the newest item by name."""
    return f"https://girder.math.unistra.fr/api/v1/file/{record[kind + '_id']}/download"


def fetch(record: dict, kind: str) -> bytes:
    """Check the manifest digest before opening a downloaded file."""
    with urlopen(download_url(record, kind), timeout=45) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != record[kind + "_sha256"]:
        raise ValueError(f"Unexpected {kind} digest in {record['folder']}")
    return data


def verify(key: str, record: dict, view: dict) -> None:
    """Compare the archived inputs, measurements and scene with their recipes."""
    recipe = json.loads(fetch(record, "recipe"))
    if recipe["case"] != key.replace("-", "/", 1) or recipe["sha256"] != record["archive_sha256"]:
        raise ValueError(f"{key} uses a different reference run")
    with ZipFile(io.BytesIO(fetch(record, "archive"))) as archive:
        case = record["case_file"]
        if case != recipe["case_file"] or case not in archive.namelist():
            raise ValueError(f"{key} has no matching EnSight case")
        for path, digest in recipe.get("inputs", {}).items():
            if hashlib.sha256(archive.read(path)).hexdigest() != digest:
                raise ValueError(f"Changed input {path}")
        for path, series in recipe.get("measures", {}).items():
            data = archive.read(path)
            if hashlib.sha256(data).hexdigest() != series["sha256"]:
                raise ValueError(f"Changed measurements in {path}")
            if len(data.splitlines()) - 1 != series["samples"]:
                raise ValueError(f"Incomplete measurements in {path}")
    # The original cantilever recipe describes the PNG and predates the 3D view.
    if key != "solid-cantilever":
        if recipe["scene_sha256"] != record["scene_sha256"] or recipe["view"] != view:
            raise ValueError(f"Changed scene recipe for {key}")
        if recipe["exported_time"] != view.get("time", 0):
            raise ValueError(f"Incorrect saved time for {key}")
    with ZipFile(io.BytesIO(fetch(record, "scene"))) as scene:
        if json.loads(scene.read("index.json"))["feelpp"] != view:
            raise ValueError(f"Unexpected display settings for {key}")
        surface = json.loads(scene.read("surface/index.json"))
        for field in view["fields"]:
            arrays = surface[field["association"] + "Data"]["arrays"]
            if field["name"] not in {a["data"]["name"] for a in arrays}:
                raise ValueError(f"Missing field {field['name']} in {key}")


def main() -> None:
    """Read each referenced file anonymously without a solver or a VTK install."""
    manifest = json.loads(RESULTS.read_text())
    views = json.loads(SCENES.read_text())
    for key, record in manifest["examples"].items():
        verify(key, record, views[key])
        print(f"Verified {key}")


if __name__ == "__main__":
    main()
