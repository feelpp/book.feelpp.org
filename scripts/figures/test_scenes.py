# SPDX-FileContributor: Christophe Prud'homme <christophe.prudhomme@feelpp.org>
#
# SPDX-FileCopyrightText: 2026 University of Strasbourg
#
# SPDX-License-Identifier: GPL-3.0-only

"""Check the launch catalog, surface recipes and rendered pages offline."""

from __future__ import annotations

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
CATALOG = check.ROOT.parent / "containers/release.json"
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
        self.assertIn(f"/archive/{self.manifest['launcher']}.zip#subdirectory=ops/cli", guide)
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

    @unittest.skipUnless(START.is_file(), "Build the Antora site first")
    def test_study_indexes(self) -> None:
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
        guide = SceneLinks(START.read_text())
        checked = set()
        for path, keys in studies.items():
            with self.subTest(path=path):
                target = f"../../../toolboxes/latest/{path}/index.html"
                anchor = "#solid-3d" if path == "csm/cantilever" else ""
                self.assertIn(target + anchor, guide.downloads)
                page = START.parent / target
                document = page.read_text()
                if anchor:
                    self.assertIn(f'id="{anchor[1:]}"', document)
                slug = path.split("/")[1]
                links = SceneLinks(document)
                self.assertCountEqual(links.studies, [f"../_attachments/{slug}/{key}.json" for key in keys])
                for href in links.studies:
                    index = page.parent / href
                    self.check_study_index(index)
                    if index.stem in self.results:
                        checked.add(index.stem)
        self.assertEqual(checked, {"solid-cantilever", "electric-quarter-turn", "heat-thermo2d",
                                   "thermoelectric-test", "heatfluid-cavity"})
