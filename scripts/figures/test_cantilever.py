# SPDX-FileContributor: Christophe Prud'homme <christophe.prudhomme@feelpp.org>
#
# SPDX-FileCopyrightText: 2026 University of Strasbourg
#
# SPDX-License-Identifier: GPL-3.0-only

"""Check the Solid reference without contacting Girder or importing VTK."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import cantilever


class Reference(unittest.TestCase):
    """Keep the rendered guide and its pinned dataset consistent."""

    def setUp(self) -> None:
        """Read the recipe used to make the published PNG."""
        self.recipe = json.loads(cantilever.RECIPE.read_text(encoding="utf-8"))
        self.png = cantilever.ROOT / self.recipe["image"]

    def test_offline_check(self) -> None:
        """Reject a changed script, recipe or image in a private copy."""
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            script = root / "scripts/figures/cantilever.py"
            script.parent.mkdir(parents=True)
            recipe = script.with_suffix(".json")
            png = root / self.recipe["image"]
            png.parent.mkdir(parents=True)
            script.write_bytes(cantilever.SCRIPT.read_bytes())
            recipe.write_bytes(cantilever.RECIPE.read_bytes())
            for source in (cantilever.VIEW, cantilever.LOCK):
                (script.parent / source.name).write_bytes(source.read_bytes())
            png.write_bytes(self.png.read_bytes())
            command = [sys.executable, "-IS", str(script), "--check"]
            subprocess.run(command, check=True, capture_output=True)
            changed = dict(self.recipe, sha256="0" * 64)
            for path, data in (
                (script, script.read_bytes() + b"\n"),
                (png, b"damaged"),
                (script.parent / cantilever.VIEW.name, b"{}"),
                (recipe, json.dumps(changed).encode()),
            ):
                with self.subTest(path=path.name):
                    saved = path.read_bytes()
                    path.write_bytes(data)
                    result = subprocess.run(command, check=False, capture_output=True, text=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Stale or missing cantilever figure", result.stderr)
                    path.write_bytes(saved)

    def test_archive_digest(self) -> None:
        """Reject unrelated bytes before extraction or scientific imports."""
        with tempfile.TemporaryDirectory() as name:
            archive = Path(name) / "wrong.zip"
            archive.write_bytes(b"wrong dataset")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                cantilever.reproduce(archive, self.recipe, Path(name) / "beam.png")

    def test_published_guide(self) -> None:
        """Check the figure, quantities and public ZIP link in the built book."""
        folder = Path("build/site/user/latest/install")
        page = (folder / "start.html").read_text(encoding="utf-8")
        image = "_images/solid/cantilever.png"
        self.assertEqual(self.png.read_bytes(), (folder / image).read_bytes())
        self.assertIn(f'src="{image}"', page)
        self.assertIn(f'href="{image}"', page)
        file_id = self.recipe["girder_file_id"]
        self.assertRegex(file_id, r"^[0-9a-f]{24}$")
        self.assertIn(f'href="https://girder.math.unistra.fr/api/v1/file/{file_id}/download"', page)
        self.assertIn(self.recipe["case_file"], page)
        values = self.recipe["values"]
        self.assertIn(f"{-values['tip_mean_y_m'] * 1e3:.3f} mm", page)
        self.assertIn(f"{values['von_mises_max_Pa'] * 1e-6:.2f} MPa", page)
        self.assertIn(f"Solid cantilever in {self.recipe['feelpp']}", page)
        self.assertIn(f"magnified {self.recipe['view']['deformation_scale']} times", page)
