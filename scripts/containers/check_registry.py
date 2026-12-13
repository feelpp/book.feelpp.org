#!/usr/bin/env python3
"""Read only the eight public image manifests. Never fetch a layer."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

CAT = json.loads(Path(__file__).with_name("release.json").read_text())
HOST = "https://ghcr.io"
ROOT = HOST + "/v2/feelpp/feelpp/manifests/"
ACCEPT = ", ".join(["application/vnd.oci.image.index.v1+json",
                    "application/vnd.oci.image.manifest.v1+json",
                    "application/vnd.docker.distribution.manifest.list.v2+json",
                    "application/vnd.docker.distribution.manifest.v2+json"])


def get(url, headers=()):
    reply = subprocess.run(["gh", "api", url, *headers], capture_output=True, timeout=30)
    if reply.returncode:
        # Keep transient authorization data out of output.
        raise RuntimeError("Unable to read public metadata for " + url.split("?")[0])
    return reply.stdout


def main():
    if CAT["registry"] != "ghcr.io/feelpp/feelpp":
        raise ValueError("Unexpected registry")
    token = json.loads(get(HOST + "/token?service=ghcr.io&scope=repository:feelpp/feelpp:pull"))["token"]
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
                if (len(layers) != 1 or layers[0]["mediaType"] != "application/vnd.sylabs.sif.layer.v1.sif"
                        or layers[0]["digest"] != "sha256:" + p["sif_sha256"]
                        or layers[0]["size"] != p["sif_bytes"]):
                    raise ValueError("SIF descriptor changed for " + tag)
            count += 1
            size += len(data)
            print("OK", tag)
    print(f"{count} manifests, {size} bytes of manifest data, no image layers downloaded")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as e:
        sys.exit("Registry check failed. " + ("Request timed out." if isinstance(e, subprocess.TimeoutExpired) else str(e)))
