# SPDX-FileContributor: Christophe Prud'homme <christophe.prudhomme@feelpp.org>
#
# SPDX-FileCopyrightText: 2026 University of Strasbourg
#
# SPDX-License-Identifier: GPL-3.0-only

"""Check the launch catalog, surface recipes and rendered pages offline."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import check_scenes as check

SITE = Path("build/site")
START = SITE / "user/latest/install/start.html"
CATALOG = check.ROOT.parents[1] / "docs/user/modules/ROOT/partials/solver-release.json"
MANUAL_STUDIES = {"electric-quarter-turn": "quarterturn", "heat-thermo2d": "thermo2d"}
COUPLED_STUDIES = {"thermoelectric-test": "joule-heating", "heatfluid-cavity": "naturalconvection"}
# The steady Joule study has a separate regional balance, not a sampled curve.
MATERIALS_SHA256 = "9b1510ead9f4ab5a11f9cd3e775a3a7b4ccba8c057b09e62d3226ac94320977e"


class SceneLinks(HTMLParser):
    """Collect viewer links separately from ordinary file downloads."""

    def __init__(self, page: str) -> None:
        super().__init__()
        self.scenes: list[str] = []
        self.studies: list[str] = []
        self.downloads: list[str] = []
        self.feed(page)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag != "a":
            return
        link = dict(attrs)
        classes = link.get("class", "").split()
        if "study-view" in classes:
            self.studies.append(link["href"])
        elif "vtk-scene" in classes:
            self.scenes.append(link["href"])
        elif "href" in link:
            self.downloads.append(link["href"])


class Scenes(unittest.TestCase):
    """Match one independently downloadable surface to each packaged example."""

    def setUp(self) -> None:
        self.manifest = json.loads(check.RESULTS.read_text())
        self.results = self.manifest["examples"]
        self.views = json.loads(check.SCENES.read_text())
        self.catalog = json.loads(CATALOG.read_text())

    def test_inventory(self) -> None:
        """Reject a missing example, a reused file or a mismatched solver release."""
        keys = {key.replace(" ", "-") for key in self.catalog["examples"]}
        self.assertEqual(self.manifest["solver"], self.catalog["commit"])
        self.assertRegex(self.manifest["launcher"], r"^[a-f0-9]{40}$")
        self.assertEqual(set(self.results), keys)
        self.assertEqual(set(self.views), keys)
        files = set()
        for key, record in self.results.items():
            with self.subTest(key=key):
                self.assertEqual(record["folder"].split("/")[-2], self.catalog["release"])
                self.assertRegex(record["folder_id"], r"^[0-9a-f]{24}$")
                for kind in ("archive", "recipe", "scene"):
                    file_id = record[kind + "_id"]
                    self.assertRegex(file_id, r"^[0-9a-f]{24}$")
                    self.assertNotIn(file_id, files)
                    files.add(file_id)
                    self.assertRegex(record[kind + "_sha256"], r"^[0-9a-f]{64}$")
                fields = self.views[key]["fields"]
                self.assertTrue(fields)
                self.assertEqual(len({f["name"] for f in fields}), len(fields))
                for field in fields:
                    self.assertIn(field["association"], {"point", "cell"})
                    self.assertIsInstance(field["unit"], str)

    def test_reference_frames(self) -> None:
        """Preserve the measured end times and the independent cantilever figure."""
        self.assertEqual(self.views["heat-thermo2d"]["time"], 9.975)
        self.assertEqual(self.views["fluid-cfd3-start"]["time"], 0.1)
        key = "solid-cantilever"
        recipe = (check.ROOT / "cantilever.json").read_bytes()
        self.assertEqual(hashlib.sha256(recipe).hexdigest(), self.results[key]["recipe_sha256"])
        beam = json.loads(recipe)
        self.assertEqual(self.results[key]["archive_sha256"], beam["sha256"])
        self.assertEqual(self.results[key]["archive_id"], beam["girder_file_id"])
        self.assertEqual(self.views[key]["warp"]["factor"], beam["view"]["deformation_scale"])
        fields = {field["source"]: field["association"] for field in self.views[key]["fields"]}
        self.assertEqual(fields["solid.displacement"], "point")
        self.assertEqual(fields["solid.von_mises_criterion"], "cell")

    def test_wrong_digest(self) -> None:
        """Stop before parsing a damaged remote file."""
        with (
            patch.object(check, "urlopen", return_value=io.BytesIO(b"wrong file")),
            self.assertRaisesRegex(ValueError, "digest"),
        ):
            check.fetch(self.results["solid-cantilever"], "scene")

    def check_study_index(self, index: Path) -> dict:
        """Check the indexed scene, archive and local measurements against their digests."""
        record = json.loads(index.read_bytes())[index.stem]
        self.assertEqual(record["scene"]["format"], "surface-1")
        if "samples" in record:
            table = record["samples"]
            data = (index.parent / table["href"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), table["sha256"])
        if index.stem in self.results:
            registered = self.results[index.stem]
            for asset in ("scene", "archive"):
                self.assertEqual(record[asset]["file_id"], registered[asset + "_id"])
                self.assertEqual(record[asset]["sha256"], registered[asset + "_sha256"])
        return record

    @unittest.skipUnless(START.is_file(), "Build the Antora site first")
    def test_published_examples(self) -> None:
        """Keep the rendered command and downloads together in the correct case."""
        guide = START.read_text()
        self.assertIn(self.catalog["launcher"]["package"], guide)
        self.assertIn("https://pypi.org/project/feelpp-cli/0.1.0/", guide)
        beam = self.results["solid-cantilever"]
        start = SceneLinks(guide)
        self.assertEqual(start.studies, ["../../../toolboxes/latest/csm/_attachments/cantilever/solid-cantilever.json"])
        self.assertIn(check.download_url(beam, "scene"), start.downloads)
        for key, record in self.results.items():
            with self.subTest(key=key):
                module = record["folder"].split("/")[0]
                manual = SITE / "toolboxes/latest" / module / "manual.html"
                section = manual.read_text().split(f'id="{key}"', 1)
                self.assertEqual(len(section), 2)
                body = section[1].split("<h3", 1)[0].split("<h2", 1)[0]
                self.assertIn("fpp run " + key.replace("-", " ", 1) + "</code>", body)
                links = SceneLinks(body)
                # The book also builds against the release with direct coupled scenes.
                if key in MANUAL_STUDIES or (key in COUPLED_STUDIES and links.studies):
                    slug = (MANUAL_STUDIES | COUPLED_STUDIES)[key]
                    folder = f"_attachments/{slug}"
                    self.assertEqual(links.scenes, [])
                    self.assertEqual(links.studies, [f"{folder}/{key}.json"])
                    study = self.check_study_index(manual.parent / links.studies[0])
                    if key in COUPLED_STUDIES:
                        self.assertIn(check.download_url(record, "scene"), links.downloads)
                    if key == "thermoelectric-test":
                        table = f"{folder}/materials.csv"
                        self.assertIn(table, links.downloads)
                        data = (manual.parent / table).read_bytes()
                        self.assertEqual(hashlib.sha256(data).hexdigest(), MATERIALS_SHA256)
                    else:
                        self.assertEqual(study["samples"]["href"], f"{key}.csv")
                        self.assertIn(f"{folder}/{key}.csv", links.downloads)
                else:
                    self.assertEqual(links.studies, [])
                    self.assertEqual(links.scenes, [check.download_url(record, "scene")])
                self.assertIn(check.download_url(record, "archive"), links.downloads)
                self.assertIn(check.download_url(record, "recipe"), links.downloads)
                if "time" in self.views[key]:
                    self.assertIn(f"{key}.svg", body)
                    self.assertIn("Time mean", body)

    def check_heat_download(self, asset: dict, path: Path) -> None:
        """Check an immutable Girder file or verify the local preview ZIP offline."""
        self.assertRegex(asset["sha256"], r"^[a-f0-9]{64}$")
        self.assertIs(type(asset["size"]), int)
        self.assertGreater(asset["size"], 0)
        if "file_id" in asset:
            self.assertNotIn("href", asset)
            self.assertRegex(asset["file_id"], r"^[a-f0-9]{24}$")
        else:
            self.assertEqual(asset["href"], path.name)
            self.assertEqual(path.stat().st_size, asset["size"])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), asset["sha256"])

    def check_heat_studies(self, heat: Path, plate: SceneLinks) -> None:
        """Keep the original plate reference through the joint plate and room transition."""
        room = SceneLinks((heat / "2Dbuilding/index.html").read_text())
        assets = heat / "_attachments"
        reference = "../_attachments/thermo2d/heat-thermo2d.json"
        study = self.check_study_index(assets / "thermo2d/heat-thermo2d.json")
        self.assertEqual(study["samples"]["href"], "heat-thermo2d.csv")
        self.assertIn("../_attachments/thermo2d/heat-thermo2d.csv", plate.downloads)
        for kind in ("archive", "recipe", "scene"):
            self.assertIn(check.download_url(self.results["heat-thermo2d"], kind), plate.downloads)
        self.assertEqual(plate.scenes + room.scenes, [])
        if plate.studies == [reference]:
            self.assertEqual(room.studies, [])
            for slug in ("thermo2d", "2Dbuilding"):
                self.assertFalse((assets / slug / "history.json").exists())
            return

        self.assertIn(reference, plate.downloads)
        downloads = []
        for slug, page, group, strides, clock, initial, ranges in (
            ("thermo2d", plate, "heat-plate", {"plate-film": 1, "plate-film-fine": 2},
             [i / 40 for i in range(400)], 0.65, [[290, 310], [-2, 120]]),
            ("2Dbuilding", room, "heat-rooms", {"two-room": 3, "two-room-coarse": 1},
             list(range(0, 50000, 300)), 1800, [[280, 310], [0, 1200]]),
        ):
            self.assertEqual(page.studies, [f"../_attachments/{slug}/history.json"])
            folder = assets / slug
            runs = json.loads((folder / "history.json").read_bytes())
            self.assertEqual(list(runs), list(strides))
            for name, run in runs.items():
                with self.subTest(run=name):
                    self.assertIn(f"../_attachments/{slug}/{name}.csv", page.downloads)
                    with (folder / f"{name}.csv").open(newline="") as stream:
                        times = [float(row["time_s"]) for row in csv.DictReader(stream)]
                    self.assertEqual(times, clock)
                    # The reduced views also keep the first step and the final state.
                    saved = [t for i, t in enumerate(times)
                             if i % strides[name] == 0 or i in (1, len(times) - 1)]
                    self.assertEqual(run["states"], len(saved))
                    self.assertEqual(run["initial"], saved.index(initial))
                    self.assertEqual(run["timeUnit"], "s")
                    self.assertEqual(run["group"], group)
                    self.assertEqual(run["scene"]["format"], "paired-p1-1")
                    self.assertEqual([c["name"] for c in run["components"]],
                                     ["Temperature (K)", "Energy density (kJ/m³)"])
                    self.assertEqual([c["range"] for c in run["components"]], ranges)
                    for kind, suffix in (("scene", "-fields"), ("archive", "")):
                        asset = run[kind]
                        self.check_heat_download(asset, folder / f"heat-{name}{suffix}.zip")
                        downloads.append(asset)
        self.assertEqual(len({asset["sha256"] for asset in downloads}), 8)
        remote = [asset["file_id"] for asset in downloads if "file_id" in asset]
        self.assertIn(len(remote), (0, 8))
        self.assertEqual(len(remote), len(set(remote)))

    def test_study_indexes(self) -> None:
        """Check field identities in each built edition of the book."""
        builds = [site for site in (SITE, Path("build/dev")) if site.is_dir()]
        if not builds:
            self.skipTest("Build the Antora site first")
        for site in builds:
            for edition in ("latest", "0.112"):
                start = site / f"user/{edition}/install/start.html"
                if edition != "latest" and not start.is_file():
                    continue
                with self.subTest(site=site, edition=edition):
                    self.check_study_indexes(start, edition)

    def check_study_indexes(self, start: Path, edition: str) -> None:
        """Check field identities across the installation guide, Toolbox and result catalog."""
        studies = {
            "csm/cantilever": ["cantilever-2d", "solid-cantilever"],
            "csm/NAFEMS-le10": ["solid-le10"],
            "csm/pendulum2D": ["solid-pendulum-2d"],
            "csm/pendulum3D": ["solid-pendulum-3d-start"],
            "electric/quarterturn": ["electric-quarter-turn"],
            "heat/thermo2d": ["heat-thermo2d"],
            "thermoelectric/joule-heating": ["thermoelectric-test"],
            "heatfluid/naturalconvection": ["heatfluid-cavity"],
        }
        guide = SceneLinks(start.read_text())
        checked = set()
        for path, keys in studies.items():
            with self.subTest(path=path):
                target = f"../../../toolboxes/{edition}/{path}/index.html"
                anchor = "#solid-3d" if path == "csm/cantilever" else ""
                self.assertIn(target + anchor, guide.downloads)
                page = start.parent / target
                document = page.read_text()
                if anchor:
                    self.assertIn(f'id="{anchor[1:]}"', document)
                slug = path.split("/")[1]
                links = SceneLinks(document)
                if path == "heat/thermo2d":
                    self.check_heat_studies(page.parent.parent, links)
                    checked.add("heat-thermo2d")
                    continue
                self.assertCountEqual(links.studies, [f"../_attachments/{slug}/{key}.json" for key in keys])
                for href in links.studies:
                    index = page.parent / href
                    self.check_study_index(index)
                    if index.stem in self.results:
                        checked.add(index.stem)
        self.assertEqual(checked, {"solid-cantilever", "electric-quarter-turn", "heat-thermo2d",
                                   "thermoelectric-test", "heatfluid-cavity"})
