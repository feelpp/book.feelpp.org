#!/usr/bin/env python3
"""Check rendered Antora articles without pulling images or executing examples."""
import argparse
import collections
import gzip
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
CATALOG = json.loads((HERE / "release.json").read_text())
REGISTRY = CATALOG["registry"]
PROFILES = list(CATALOG["profiles"].values())
OCI = {REGISTRY + ":" + p["docker"] for p in PROFILES}
OCI.update(REGISTRY + "@" + p["digest"] for p in PROFILES)
SIFS = {REGISTRY + ":" + p["sif_tag"] for p in PROFILES if "sif_tag" in p}
IMAGE = re.compile(
    r"(?<![\w./-])(?:(?:docker|oras)://)?(?:(?:ghcr\.io|docker\.io)/)?"
    r"feel(?:pp)?/(?:feelpp(?:-toolboxes|-dev|-env)?|apps|toolboxes|angiotk)"
    r"(?:@sha256:[0-9a-f]{64}|:[\w.-]+)?(?![\w/-])", re.I)
OTHER = {
    "old-user": re.compile(r"\bLOCAL_USER_ID\b"),
    "data-path": re.compile(r"/feel/testcases\b|\$HOME/Testcases/"),
    "old-manual": re.compile(r"(?:docs\.feelpp\.org/user/0\.110\.0-rc\.5/install/containers|book\.feelpp\.org/user-manual/)"),
    "old-layout": re.compile(r"/usr/local/share/feelpp/testcases|/usr/local/bin/feelpp_qs_\w+"),
    "site-module": re.compile(r"feelpp-toolboxes/[0-9.]+|singularity/\d+\.[\d.]+|mpirun feelpp-toolboxes"),
    "old-instructions": re.compile(r"\bfeelpp-toolboxes docker\b", re.I),
    "simg": re.compile(r"[\w.-]+\.simg\b"),
    "singularity": re.compile(r"\bsingularity\s+(?:exec|shell|run|pull|build)\b", re.I),
}
CANDIDATE = re.compile(r"docker|apptainer|singularity|/usr/local/(?:bin/feelpp_qs_|share/feelpp/testcases)|feelpp-toolboxes/\d|mpirun feelpp-toolboxes|ghcr\.io|\.simg|LOCAL_USER_ID|/feel/testcases|(?:feel(?:pp)?|docker\.io)/(?:apps|feelpp[-:]|toolboxes)|user-manual/|0\.110\.0-rc\.5/install/containers", re.I)


class Article(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.pre = self.skip = 0

    def handle_starttag(self, name, attrs):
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

    def handle_endtag(self, name):
        if name in ("script", "style", "svg"):
            self.skip -= 1
        if name == "pre":
            self.pre -= 1
            self.parts.append((False, "\n"))

    def handle_data(self, text):
        if not self.skip:
            self.parts.append((bool(self.pre), text))

    def lines(self):
        for code in (True, False):
            text = "".join(t for c, t in self.parts if c == code or t == "\n")
            for line in re.sub(r"\\\s*\n\s*", " ", text).splitlines():
                if line.strip():
                    yield code, line.strip()


def findings(fragment):
    parsed = Article()
    parsed.feed(fragment)
    parsed.close()
    for block, line in parsed.lines():
        command = block or bool(re.search(r"\b(?:docker|apptainer|singularity)\s+(?:run|pull|exec|shell|create)\b", line))
        for match in IMAGE.finditer(line):
            ref = match.group().rstrip(".")
            scheme, _, image = ref.rpartition("://")
            if image.startswith("feelpp/angiotk"):
                yield "review", "separate-project", ref
                continue
            if (scheme == "oras" and image in SIFS) or (scheme != "oras" and image in OCI and not (not scheme and re.search(r"\bapptainer\s+pull\b", line))):
                continue
            if not scheme and image in SIFS and not command:
                continue
            if image == "feelpp/feelpp" and not re.search(r"docker|image|FROM|apptainer|singularity", line, re.I):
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
                mode = "block" if command and rule in ("data-path", "old-user") and "angiotk" not in line else "review"
                yield mode, rule, match.group()


def editions(site):
    # The book's pinned Pagefind emits compressed JSON with this signature.
    # Refuse unknown metadata rather than guessing editions from URL paths.
    folder = site / "pagefind"
    count = json.loads((folder / "pagefind-entry.json").read_text())["languages"]["en"]["page_count"]
    pages = {}
    for path in (folder / "fragment").glob("*.pf_fragment"):
        raw = gzip.decompress(path.read_bytes())
        if not raw.startswith(b"pagefind_dcd"):
            raise ValueError("Unsupported Pagefind fragment. Check the index format.")
        item = json.loads(raw[len(b"pagefind_dcd"):])
        url, release = item["url"], item["filters"]["release"]
        if release not in (["archive"], ["current"]) or url in pages:
            raise ValueError("Invalid edition metadata for " + url)
        pages[url] = release[0]
    if not pages or len(pages) != count:
        raise ValueError("Empty or incomplete Pagefind index")
    return pages


def audit(site):
    pages = editions(site)
    stats, counts, visited = collections.Counter(), collections.Counter(), set()
    for file in sorted(site.rglob("*.html")):
        url = "/" + file.relative_to(site).as_posix()
        if url == "/404.html":
            continue
        content = file.read_text(encoding="utf-8")
        match = re.search(r"<article\b[^>]*>(.*?)</article>", content, re.S | re.I)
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
        raise ValueError(f"{len(missing)} indexed articles were not scanned, including {min(missing)}")
    records = [dict(edition=k[0], url=k[1], severity=k[2], rule=k[3], value=k[4], count=n)
               for k, n in sorted(counts.items())]
    return {"scanned": dict(stats), "findings": records}


def blockers(report):
    return {" ".join([v["url"], v["rule"], v["value"]]): v["count"]
            for v in report["findings"] if v["edition"] != "archive" and v["severity"] == "block"}


def check_installation(site):
    """Ensure the rendered instructions still match the catalog, even for valid but misplaced tags."""
    def commands(page):
        path = site / f"user/latest/install/{page}.html"
        html = path.read_text(encoding="utf-8")
        if "{fpp-" in html:
            raise ValueError(f"Unresolved catalog attribute in {path}")
        article = Article()
        article.feed(html)
        article.close()
        return [" ".join(line.split()) for code, line in article.lines() if code]

    platforms = commands("get")
    containers = commands("containers")
    start = commands("start")
    for name, profile in CATALOG["profiles"].items():
        image = REGISTRY + ":" + profile["docker"]
        uri = "oras://" + REGISTRY + ":" + profile["sif_tag"] if "sif_tag" in profile else "docker://" + image
        if f"docker pull {image}" not in containers or f"apptainer pull {profile['sif']} {uri}" not in containers:
            raise ValueError(f"Missing Docker or Apptainer command for {name}")
        if "apt" in profile and not any(f"] {profile['apt']} {name} latest" in line for line in platforms):
            raise ValueError(f"Missing APT source for {name}")
    example = CATALOG["examples"]["solid cantilever"]
    if not start or start[0] != "fpp run solid cantilever":
        raise ValueError("Check the first simulation command")
    solver = f"{example['program']} --config-file {example['config']}"
    if sum(solver in line for line in start) != 3:
        raise ValueError("Check the native, Docker and Apptainer examples")
    version = CATALOG["profiles"]["noble"]["package"]
    if not all(any(f"{pkg}={version}" in line for line in start) for pkg in example["packages"]):
        raise ValueError("Check the solver and data package versions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path, nargs="?", default=Path("build/site"))
    parser.add_argument("--report", type=Path)
    baseline = parser.add_mutually_exclusive_group()
    baseline.add_argument("--baseline", type=Path)
    baseline.add_argument("--write-baseline", type=Path)
    args = parser.parse_args()
    check_installation(args.site)
    report = audit(args.site)
    if args.report:
        args.report.write_text(json.dumps(report, indent=2) + "\n")
    now = blockers(report)
    print("Articles", report["scanned"])
    for edition in ("current", "archive", "unindexed"):
        rows = [v for v in report["findings"] if v["edition"] == edition]
        print(edition, len({r["url"] for r in rows}), "flagged pages,",
              len({r["url"] for r in rows if r["severity"] == "block"}), "with command issues")
    if args.write_baseline:
        with args.write_baseline.open("x") as f:
            json.dump(now, f, indent=2, sort_keys=True)
            f.write("\n")
        return 0
    before = json.loads(args.baseline.read_text()) if args.baseline else {}
    new = collections.Counter(now) - collections.Counter(before)
    for entry, n in sorted(new.items()):
        print(f"+{n} {entry}", file=sys.stderr)
    print(len(new), "new issues,", len(collections.Counter(before) - collections.Counter(now)), "reduced or resolved")
    return int(bool(new))


if __name__ == "__main__":
    sys.exit(main())
