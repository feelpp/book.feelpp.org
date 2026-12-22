# SPDX-FileContributor: Christophe Prud'homme <christophe.prudhomme@feelpp.org>
#
# SPDX-FileCopyrightText: 2026 University of Strasbourg
#
# SPDX-License-Identifier: GPL-3.0-only

"""Compare public image manifests with the release catalog without fetching layers."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

CAT = json.loads(
    (Path(__file__).resolve().parents[2] / "docs/user/modules/ROOT/partials/solver-release.json").read_text()
)
HOST = "https://ghcr.io"
ROOT = HOST + "/v2/feelpp/feelpp/manifests/"
ACCEPT = (
    "application/vnd.oci.image.index.v1+json, "
    "application/vnd.oci.image.manifest.v1+json, "
    "application/vnd.docker.distribution.manifest.list.v2+json, "
    "application/vnd.docker.distribution.manifest.v2+json"
)


def get(url: str, headers: tuple[str, ...] = ()) -> bytes:
    """Read registry metadata through the GitHub CLI.

    Parameters
    ----------
    url, headers
        Registry URL and optional CLI header arguments.

    Returns
    -------
    bytes
        Unmodified response body for digest verification.

    Raises
    ------
    RuntimeError
        A request failed or timed out. Diagnostics exclude authorization headers.

    """
    try:
        reply = subprocess.run(
            ["gh", "api", url, *headers], capture_output=True, timeout=30, check=False
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("Request timed out.") from None
    if reply.returncode:
        # Keep transient authorization data out of output.
        raise RuntimeError("Unable to read public metadata for " + url.split("?")[0])
    return reply.stdout


def main() -> None:
    """Check all public manifest digests and SIF descriptors.

    Raises
    ------
    ValueError
        A tag or descriptor differs from the release catalog.
    RuntimeError
        The GitHub CLI could not fetch metadata.

    """
    if CAT["registry"] != "ghcr.io/feelpp/feelpp":
        raise ValueError("Unexpected registry")
    token = json.loads(get(HOST + "/token?service=ghcr.io&scope=repository:feelpp/feelpp:pull"))[
        "token"
    ]
    headers = ("-H", "Authorization: Bearer " + token, "-H", "Accept: " + ACCEPT)
    count = size = 0
    for p in CAT["profiles"].values():
        for key in ("docker", "sif_tag"):
            if key not in p:
                continue
            tag = p[key]
            if not tag or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-._" for c in tag):
                raise ValueError("Invalid tag")
            data = get(ROOT + tag, headers)
            obj = json.loads(data)
            if key == "docker":
                if "sha256:" + hashlib.sha256(data).hexdigest() != p["digest"]:
                    raise ValueError("Image digest changed for " + tag)
            else:
                layers = obj.get("layers", [])
                if (
                    len(layers) != 1
                    or layers[0]["mediaType"] != "application/vnd.sylabs.sif.layer.v1.sif"
                    or layers[0]["digest"] != "sha256:" + p["sif_sha256"]
                    or layers[0]["size"] != p["sif_bytes"]
                ):
                    raise ValueError("SIF descriptor changed for " + tag)
            count += 1
            size += len(data)
            print("OK", tag)
    print(f"{count} manifests, {size} bytes of manifest data, no image layers downloaded")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, RuntimeError) as error:
        sys.exit(f"Registry check failed. {error}")
