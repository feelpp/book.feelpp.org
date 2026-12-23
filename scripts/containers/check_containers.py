# SPDX-FileContributor: Christophe Prud'homme <christophe.prudhomme@feelpp.org>
#
# SPDX-FileCopyrightText: 2026 University of Strasbourg
#
# SPDX-License-Identifier: GPL-3.0-only

"""Check rendered Antora articles without pulling images or executing examples."""

from __future__ import annotations

import argparse
import collections
import gzip
import json
import re
import shlex
import sys
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
CATALOG = json.loads(
    (HERE.parents[1] / "docs/user/modules/ROOT/partials/solver-release.json").read_text()
)
REGISTRY = CATALOG["registry"]
PROFILES = list(CATALOG["profiles"].values())
OCI = {REGISTRY + ":" + p["docker"] for p in PROFILES}
OCI.update(REGISTRY + "@" + p["digest"] for p in PROFILES)
SIFS = {REGISTRY + ":" + p["sif_tag"] for p in PROFILES if "sif_tag" in p}
IMAGE = re.compile(
    r"(?<![\w./-])(?:(?:docker|oras)://)?(?:(?:ghcr\.io|docker\.io)/)?"
    r"feel(?:pp)?/(?:feelpp(?:-toolboxes|-dev|-env)?|apps|toolboxes|angiotk)"
    r"(?:@sha256:[0-9a-f]{64}|:[\w.-]+)?(?![\w/-])",
    re.IGNORECASE,
)
OTHER = {
    "old-user": re.compile(r"\bLOCAL_USER_ID\b"),
    "data-path": re.compile(r"/feel/testcases\b|\$HOME/Testcases/"),
    "old-manual": re.compile(
        r"(?:docs\.feelpp\.org/user/0\.110\.0-rc\.5/install/containers|book\.feelpp\.org/user-manual/)"
    ),
    "old-layout": re.compile(r"/usr/local/share/feelpp/testcases|/usr/local/bin/feelpp_qs_\w+"),
    "site-module": re.compile(
        r"feelpp-toolboxes/[0-9.]+|singularity/\d+\.[\d.]+|mpirun feelpp-toolboxes"
    ),
    "old-instructions": re.compile(r"\bfeelpp-toolboxes docker\b", re.IGNORECASE),
    "simg": re.compile(r"[\w.-]+\.simg\b"),
    "singularity": re.compile(r"\bsingularity\s+(?:exec|shell|run|pull|build)\b", re.IGNORECASE),
}
CANDIDATE = re.compile(
    r"docker|apptainer|singularity|/usr/local/(?:bin/feelpp_qs_|share/feelpp/testcases)|"
    r"feelpp-toolboxes/\d|mpirun feelpp-toolboxes|ghcr\.io|\.simg|LOCAL_USER_ID|/feel/testcases|"
    r"(?:feel(?:pp)?|docker\.io)/(?:apps|feelpp[-:]|toolboxes)|user-manual/|"
    r"0\.110\.0-rc\.5/install/containers",
    re.IGNORECASE,
)


class Article(HTMLParser):
    """Separate article prose and code without executing embedded scripts."""

    def __init__(self) -> None:
        """Start with an empty set of text fragments."""
        super().__init__()
        self.parts: list[tuple[bool, str]] = []
        self.pre = self.skip = 0

    def handle_starttag(self, name: str, attrs: list[tuple[str, str | None]]) -> None:
        """Track code blocks, line breaks and legacy manual links."""
        if name in ("script", "style", "svg"):
            self.skip += 1
        if name in ("pre", "p", "div", "br", "li", "tr", "h2", "h3"):
            self.parts.append((False, "\n"))
        if name == "pre":
            self.pre += 1
        if name == "a":
            href = dict(attrs).get("href") or ""
            if OTHER["old-manual"].search(href):
                self.parts.append((False, "\n" + href + "\n"))

    def handle_endtag(self, name: str) -> None:
        """Close the current code block or ignored element."""
        if name in ("script", "style", "svg"):
            self.skip -= 1
        if name == "pre":
            self.pre -= 1
            self.parts.append((False, "\n"))

    def handle_data(self, text: str) -> None:
        """Capture visible article text in source order."""
        if not self.skip:
            self.parts.append((bool(self.pre), text))

    def lines(self) -> Iterator[tuple[bool, str]]:
        """Yield the code flag and text of each nonempty logical line."""
        for code in (True, False):
            text = "".join(t for c, t in self.parts if c == code or t == "\n")
            for line in re.sub(r"\\\s*\n\s*", " ", text).splitlines():
                if line.strip():
                    yield code, line.strip()


def findings(fragment: str) -> Iterator[tuple[str, str, str]]:
    """Yield the severity, rule and matched reference for each issue in an HTML fragment."""
    parsed = Article()
    parsed.feed(fragment)
    parsed.close()
    for block, line in parsed.lines():
        command = block or bool(
            re.search(
                r"\b(?:docker|apptainer|singularity)\s+(?:run|pull|exec|shell|create)\b", line
            )
        )
        for match in IMAGE.finditer(line):
            ref = match.group().rstrip(".")
            scheme, _, image = ref.rpartition("://")
            if image.startswith("feelpp/angiotk"):
                yield "review", "separate-project", ref
                continue
            docker = re.search(r"\bdocker\s+(?:pull|run|create)\b", line)
            apptainer = re.search(r"\bapptainer\s+(?:pull|exec|run|shell)\b", line)
            if image in OCI:
                if not scheme and not apptainer:
                    continue
                if scheme == "docker" and not docker:
                    continue
            if image in SIFS and not docker and (scheme == "oras" or (not scheme and not command)):
                continue
            if image == "feelpp/feelpp" and not re.search(
                r"docker|image|FROM|apptainer|singularity", line, re.IGNORECASE
            ):
                continue
            if image in SIFS or image in OCI:
                rule = "transport"
            elif image.startswith("ghcr.io/"):
                rule = "outside-release"
            else:
                rule = "old-image"
            yield ("block" if command else "review"), rule, ref
        for rule, pattern in OTHER.items():
            for match in pattern.finditer(line):
                mode = (
                    "block"
                    if command and rule in ("data-path", "old-user") and "angiotk" not in line
                    else "review"
                )
                yield mode, rule, match.group()


def editions(site: Path) -> dict[str, str]:
    """Map each indexed URL to its edition, rejecting incomplete Pagefind metadata."""
    # The book's pinned Pagefind emits compressed JSON with this signature.
    # Refuse unknown metadata rather than guessing editions from URL paths.
    folder = site / "pagefind"
    count = json.loads((folder / "pagefind-entry.json").read_text())["languages"]["en"][
        "page_count"
    ]
    pages = {}
    for path in (folder / "fragment").glob("*.pf_fragment"):
        raw = gzip.decompress(path.read_bytes())
        if not raw.startswith(b"pagefind_dcd"):
            raise ValueError("Unsupported Pagefind fragment. Check the index format.")
        item = json.loads(raw[len(b"pagefind_dcd") :])
        url, release = item["url"], item["filters"]["release"]
        if release not in (["archive"], ["current"]) or url in pages:
            raise ValueError("Invalid edition metadata for " + url)
        pages[url] = "current" if url.split("/")[1:3] in [
            [component, edition]
            for component in ("user", "dev", "mor", "toolboxes")
            for edition in ("latest", CATALOG["release"][1:].rsplit(".", 1)[0])
        ] else release[0]
    if not pages or len(pages) != count:
        raise ValueError("Empty or incomplete Pagefind index")
    return pages


def audit(site: Path) -> dict[str, Any]:
    """Scan all articles, including pages that do not appear in Pagefind.

    Parameters
    ----------
    site
        Root of a completed Antora build.

    Returns
    -------
    dict
        Article counts by edition and findings grouped by URL, rule and value.

    """
    pages = editions(site)
    stats, counts, visited = collections.Counter(), collections.Counter(), set()
    for file in sorted(site.rglob("*.html")):
        url = "/" + file.relative_to(site).as_posix()
        if url == "/404.html":
            continue
        content = file.read_text(encoding="utf-8")
        match = re.search(r"<article\b[^>]*>(.*?)</article>", content, re.DOTALL | re.IGNORECASE)
        if not match:
            continue
        visited.add(url)
        edition = pages.get(url, "unindexed")
        stats[edition] += 1
        body = match[1]
        if CANDIDATE.search(body):
            for mode, rule, token in findings(body):
                if url.startswith("/angiotk/"):
                    mode = "review"
                counts[edition, url, mode, rule, token] += 1
    if missing := set(pages) - visited:
        raise ValueError(
            f"{len(missing)} indexed articles were not scanned, including {min(missing)}"
        )
    records = [
        {"edition": edition, "url": url, "severity": mode, "rule": rule, "value": token, "count": n}
        for (edition, url, mode, rule, token), n in sorted(counts.items())
    ]
    return {"scanned": dict(stats), "findings": records}


def blockers(report: dict[str, Any]) -> dict[str, int]:
    """Count blocking references outside archived editions by page, rule and value."""
    return {
        " ".join([v["url"], v["rule"], v["value"]]): v["count"]
        for v in report["findings"]
        if v["edition"] != "archive" and v["severity"] == "block"
    }


class _Instructions(HTMLParser):
    """Keep instructions and example output in separate, named listings."""

    def __init__(self) -> None:
        super().__init__()
        self.section = ""
        self.blocks: dict[str, list[str]] = {}
        self.code: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        identifier = attributes.get("id")
        classes = (attributes.get("class") or "").split()
        if tag in {"h2", "h3", "h4"} or (identifier and "listingblock" in classes):
            self.section = identifier or ""
        if tag == "pre":
            self.code = []

    def handle_data(self, data: str) -> None:
        if self.code is not None:
            self.code.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "pre" and self.code is not None:
            text = re.sub(r"\\\s*\n\s*", " ", "".join(self.code))
            self.blocks.setdefault(self.section, []).extend(
                line.strip() for line in text.splitlines() if line.strip()
            )
            self.code = None


def _instructions(site: Path, page: str) -> dict[str, list[str]]:
    path = site / f"{page}.html"
    html = path.read_text(encoding="utf-8")
    if "{fpp-" in html:
        raise ValueError(f"Unresolved catalog attribute in {path}")
    parser = _Instructions()
    parser.feed(html)
    parser.close()
    return parser.blocks


def _check_commands(blocks: dict[str, list[str]], section: str, *expected: str) -> None:
    """Compare complete shell arguments without running or expanding them."""
    lines = blocks.get(section, [])
    if list(map(shlex.split, lines)) != list(map(shlex.split, expected)):
        raise ValueError(f"Check the commands in #{section}. Expected {expected}, found {lines}")


def _check_platforms(site: Path, edition: str = "latest") -> None:
    platforms = _instructions(site, f"user/{edition}/install/get")
    containers = _instructions(site, f"user/{edition}/install/containers")
    versions = set()
    for name, profile in CATALOG["profiles"].items():
        image = REGISTRY + ":" + profile["docker"]
        uri = (
            "oras://" + REGISTRY + ":" + profile["sif_tag"]
            if "sif_tag" in profile
            else "docker://" + image
        )
        _check_commands(
            containers, name, f"docker pull {image}", f"apptainer pull {profile['sif']} {uri}"
        )
        if "apt" in profile:
            versions.add(profile["package"])
            section = "_trixie_13" if name == "trixie" else name
            _check_commands(
                platforms,
                section,
                f"echo 'deb [signed-by=/etc/apt/keyrings/feelpp.gpg] {profile['apt']} "
                f"{name} latest' |",
                "sudo tee /etc/apt/sources.list.d/feelpp.list >/dev/null",
            )
    (version,) = versions
    _check_commands(platforms, "refresh-apt", "sudo apt update")
    packages = ["python3-feelpp", "python3-feelpp-toolboxes", "python3-feelpp-mor"]
    _check_commands(
        platforms,
        "_install_feel_debianubuntu_packages",
        "apt-cache policy " + " ".join(packages),
        "sudo apt install " + " ".join(f"{p}={version}" for p in packages),
        "dpkg-query -W " + " ".join(packages),
    )
    _check_commands(
        platforms,
        "_installation_examples",
        f"sudo apt install feelpp-toolboxes={version} feelpp-toolboxes-data={version}",
    )


def _check_output(blocks: dict[str, list[str]]) -> None:
    """Check normalized launcher output without executing any text in the book."""
    example = CATALOG["examples"]["solid cantilever"]
    profile = CATALOG["profiles"]["noble"]
    image = REGISTRY + "@" + profile["digest"]
    folder = Path("/work/feelppdb") / example["directory"]
    expected = {
        "list-output": CATALOG["launcher"]["commands"],
        "info-output": [
            f"Feel++ {CATALOG['release']} | local checks",
            "solid cantilever",
            "Native      solver not found",
            "Docker      running, image download needed",
            "Apptainer   not found",
            "…",
            "Slurm       no clients found (no allocation)",
        ],
        "download-output": [
            f"The docker image requires a download of {profile['bytes'] / 1e9:.1f} GB.",
            "Download the image and run the example? [y/N]",
        ],
        "preview-output": [
            f"docker pull {image}",
            f"mkdir -p {folder.parent} &&",
            f"mkdir {folder} &&",
            (
                "docker run --rm --pull=never --user 1000:1000 --env HOME=/results "
                f"--volume {folder}:/results --workdir /results {image} "
                f"{example['program']} --config-file {example['config']} --directory /results"
            ),
        ],
    }
    for section, lines in expected.items():
        if blocks.get(section) != lines:
            raise ValueError(f"Refresh the example output in #{section}")


def _check_first_run(blocks: dict[str, list[str]]) -> None:
    example = CATALOG["examples"]["solid cantilever"]
    noble = CATALOG["profiles"]["noble"]
    image = REGISTRY + ":" + noble["docker"]
    uri = "oras://" + REGISTRY + ":" + noble["sif_tag"]
    sif = noble["sif"]
    packages = " ".join(f"{p}={noble['package']}" for p in example["packages"])
    solver = f"{example['program']} --config-file {example['config']} --directory"
    output = f'out="$PWD/feelppdb/{example["directory"]}"'
    reserve = 'mkdir -p "$(dirname "$out")" && mkdir "$out" &&'
    run = f"fpp --release {CATALOG['release'][1:]} run solid cantilever"
    _check_commands(blocks, "first-run", run)
    _check_commands(blocks, "runtime-info", f"fpp --release {CATALOG['release'][1:]} info")
    _check_commands(blocks, "preview-run", run + " --dry-run")
    _check_commands(blocks, "custom-run", run + " --verbose --output ./another-run")
    _check_commands(blocks, "slurm-native", run + " --runtime native --slurm --dry-run")
    _check_commands(
        blocks, "slurm-apptainer", run + " --runtime apptainer --slurm sbatch --dry-run"
    )
    options = " ".join(example["native_options"]["noble"])
    _check_commands(
        blocks,
        "native",
        "sudo apt install " + packages,
        ". /etc/os-release",
        f"solid=(/usr/bin/{example['program']})",
        'if [[ "$VERSION_CODENAME" == noble ]]; then',
        f"solid+=({options})",
        "fi",
        output,
        f'{reserve} "${{solid[@]}}" --config-file {example["config"]} --directory "$out"',
    )
    _check_commands(
        blocks,
        "docker-run",
        "docker pull " + image,
        output,
        f'{reserve} docker run --rm --user "$(id -u):$(id -g)" -e HOME=/results '
        f'-v "$out:/results" -w /results {image} {solver} /results',
    )
    _check_commands(
        blocks,
        "apptainer-run",
        f"apptainer pull {sif} {uri}",
        output,
        f'{reserve} apptainer exec --cleanenv --bind "$out:/results" {sif} {solver} /results',
    )


def check_examples(site: Path) -> None:
    """Check the rendered tutorial, cluster and Quickstart commands without running them."""
    run = f"fpp --release {CATALOG['release'][1:]} run solid cantilever"
    tutorial = _instructions(site, "dev/latest/tutorial/01-OutputDirectories")
    _check_commands(tutorial, "preview-directory", f"{run} --dry-run")
    _check_commands(tutorial, "preview-custom-directory", f"{run} --output ./another-run --dry-run")
    atlas = _instructions(site, "home/infra/atlas")
    _check_commands(atlas, "atlas-apptainer", f"{run} --runtime apptainer --slurm sbatch --dry-run")
    _check_commands(atlas, "atlas-native", f"{run} --runtime native --slurm --dry-run")

    data = "/usr/share/feelpp/data/testcases"
    docker = _instructions(site, "user/latest/using/docker")
    _check_commands(docker, "docker-solid", f"{run} --runtime docker")
    image = REGISTRY + "@" + CATALOG["profiles"]["noble"]["digest"]
    for section, suffix, mpi in (("one", "", ""), ("four", "-parallel", "mpirun -np 4 ")):
        _check_commands(
            docker,
            f"laplacian-docker-{section}",
            f'out="$PWD/feelppdb/qs_laplacian/feelpp2d{suffix}"',
            'mkdir -p "$(dirname "$out")" && mkdir "$out" && '
            'docker run --rm --user "$(id -u):$(id -g)" -e HOME=/results '
            f'-v "$out:/results" -w /results {image} '
            f"{mpi}feelpp_qs_laplacian_2d --config-file {data}/quickstart/cases/feelpp2d/feelpp2d.cfg "
            f"--checker.script {data}/python/laplacian.py --directory /results",
        )

    beam = _instructions(site, "math/fem/elasticity/numerical-experiments")
    cfg = f"--config-file {data}/quickstart/elasticity/cases/cantilever/cantilever.cfg"
    _check_commands(
        beam,
        "elasticity-cantilever",
        f'feelpp_qs_elasticity_2d {cfg} --directory "$PWD/feelppdb/qs_elasticity/cantilever"',
    )
    _check_commands(
        beam,
        "elasticity-rotation",
        f"feelpp_qs_elasticity_pure_traction_2d {cfg} --functions.g={{0,0}} --functions.f={{0,0}} "
        '--functions.tau={0,0} --functions.omega=0.02 --directory "$PWD/feelppdb/qs_elasticity/pure-traction"',
    )


def check_installation(site: Path, edition: str = "latest") -> None:
    """Validate the rendered commands in each installation section.

    Parameters
    ----------
    site
        Antora output containing the current user manual.

    Raises
    ------
    ValueError
        A section is absent or its commands differ from the release catalog.

    """
    _check_platforms(site, edition)
    start = _instructions(site, f"user/{edition}/install/start")
    _check_first_run(start)
    _check_output(start)
    package = CATALOG["launcher"]["package"]
    _check_commands(start, "install-launcher", f"uv tool install {package}", f"fpp --release {CATALOG['release'][1:]} list")
    _check_commands(start, "install-launcher-pipx", f"pipx install {package}", f"fpp --release {CATALOG['release'][1:]} list")
    _check_commands(
        start,
        "install-launcher-pip",
        'python3 -m venv "$HOME/.venvs/feelpp-cli"',
        '. "$HOME/.venvs/feelpp-cli/bin/activate"',
        f"python -m pip install {package}",
        f"fpp --release {CATALOG['release'][1:]} list",
    )


def main() -> int:
    """Check a build and return one on new blockers, optionally writing JSON reports."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path, nargs="?", default=Path("build/site"))
    parser.add_argument("--report", type=Path)
    baseline = parser.add_mutually_exclusive_group()
    baseline.add_argument("--baseline", type=Path)
    baseline.add_argument("--write-baseline", type=Path)
    args = parser.parse_args()
    try:
        check_installation(args.site)
        if (args.site / "user/0.112/install/start.html").is_file():
            check_installation(args.site, "0.112")
        check_examples(args.site)
        report = audit(args.site)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    if args.report:
        args.report.write_text(json.dumps(report, indent=2) + "\n")
    now = blockers(report)
    print("Articles", report["scanned"])
    for edition in ("current", "archive", "unindexed"):
        rows = [v for v in report["findings"] if v["edition"] == edition]
        print(
            edition,
            len({r["url"] for r in rows}),
            "flagged pages,",
            len({r["url"] for r in rows if r["severity"] == "block"}),
            "with command issues",
        )
    if args.write_baseline:
        with args.write_baseline.open("x") as f:
            json.dump(now, f, indent=2, sort_keys=True)
            f.write("\n")
        return 0
    before = json.loads(args.baseline.read_text()) if args.baseline else {}
    new = collections.Counter(now) - collections.Counter(before)
    for entry, n in sorted(new.items()):
        print(f"+{n} {entry}", file=sys.stderr)
    print(
        len(new),
        "new issues,",
        len(collections.Counter(before) - collections.Counter(now)),
        "reduced or resolved",
    )
    return int(bool(new))


if __name__ == "__main__":
    sys.exit(main())
