# SPDX-FileContributor: Christophe Prud'homme <christophe.prudhomme@feelpp.org>
#
# SPDX-FileCopyrightText: 2026 University of Strasbourg
#
# SPDX-License-Identifier: GPL-3.0-only

"""Test the offline checker on small fixtures and the current Antora build."""

import gzip
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import check_containers as check
import check_registry as registry


class Audit(unittest.TestCase):
    """Distinguish valid release images from obsolete or misplaced commands."""

    def test_release(self) -> None:
        """Accept Docker digests and tags, converted OCI images and native SIF pulls."""
        for oci in check.OCI:
            for cmd in ("docker pull " + oci, "apptainer pull local.sif docker://" + oci):
                self.assertEqual(list(check.findings("<pre>" + cmd + "</pre>")), [])
        for sif in check.SIFS:
            self.assertEqual(
                list(check.findings("<pre>apptainer pull oras://" + sif + "</pre>")), []
            )

    def test_legacy_and_wrapped_lines(self) -> None:
        """Find old paths and references split across markup or shell lines."""
        text = (
            "<pre>docker run \\\n   <b>feelpp/</b>feelpp-toolboxes:latest\n"
            "--config-file /feel/testcases/old.cfg</pre>"
        )
        self.assertEqual({r[1] for r in check.findings(text)}, {"old-image", "data-path"})

    def test_transport(self) -> None:
        """Enforce the transport accepted by each runtime."""
        ref = check.REGISTRY + ":" + check.CATALOG["profiles"]["noble"]["docker"]
        for cmd in [
            "docker pull " + ref + "-sif",
            "docker pull oras://" + ref + "-sif",
            "docker run docker://" + ref,
            "apptainer pull oras://" + ref,
            "apptainer pull docker://" + ref + "-sif",
        ]:
            self.assertEqual(next(check.findings("<pre>" + cmd + "</pre>"))[1], "transport")

    def test_no_repository_link(self) -> None:
        """Exclude links to the source repository."""
        self.assertEqual(
            list(check.findings('<a href="https://github.com/feelpp/feelpp">feelpp/feelpp</a>')), []
        )

    def test_detection_and_edition_filters(self) -> None:
        """Scan current and unindexed pages and reject incomplete edition metadata."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            fragments = root / "pagefind/fragment"
            fragments.mkdir(parents=True)
            (root / "pagefind/pagefind-entry.json").write_text(
                json.dumps({"languages": {"en": {"page_count": 2}}})
            )
            for edition in ("archive", "current", "unindexed"):
                (root / (edition + ".html")).write_text(
                    "<nav>docker run feelpp/apps</nav>"
                    "<article><pre>docker run feelpp/feelpp-toolboxes</pre></article>"
                )
                if edition != "unindexed":
                    obj = {"url": "/" + edition + ".html", "filters": {"release": [edition]}}
                    (fragments / (edition + ".pf_fragment")).write_bytes(
                        gzip.compress(b"pagefind_dcd" + json.dumps(obj).encode())
                    )
            before = check.audit(root)
            self.assertEqual(len(check.blockers(before)), 2)
            self.assertEqual(len(before["findings"]), 3)
            (root / "current.html").write_text(
                "<article><pre>docker run feelpp/apps:latest</pre></article>"
            )
            after = check.audit(root)
            self.assertEqual(len(set(check.blockers(after)) - set(check.blockers(before))), 1)
            (fragments / "archive.pf_fragment").unlink()
            with self.assertRaises(ValueError):
                check.audit(root)

    def test_solid_regression(self) -> None:
        """The old Solid image must remain a new blocker after the manual update."""
        baseline = json.loads((check.HERE / "baseline.json").read_text())
        page = "/toolboxes/latest/csm/solid.html"
        image = "ghcr.io/feelpp/feelpp-toolboxes:v0.110.0-rc.5"
        findings = list(check.findings(f"<pre>docker run {image}</pre>"))
        self.assertIn(("block", "outside-release", image), findings)
        self.assertNotIn(f"{page} outside-release {image}", baseline)

    def test_registry_timeout(self) -> None:
        """Do not print transient request headers if the metadata check times out."""
        failure = subprocess.TimeoutExpired(["gh", "api", "example-header"], 30)
        with (
            mock.patch.object(subprocess, "run", side_effect=failure),
            self.assertRaises(RuntimeError) as error,
        ):
            registry.get(registry.ROOT, ("-H", "example-header"))
        self.assertNotIn("example-header", str(error.exception))


SITE = Path("build/site")
INSTALL = Path("user/latest/install")


@unittest.skipUnless((SITE / INSTALL / "start.html").is_file(), "Build the Antora site first")
class Examples(unittest.TestCase):
    """Check complete commands against independently mutated build outputs."""

    def test_rendered_examples(self) -> None:
        """Reject unsafe job submission, missing mounts and incorrect case inputs."""
        check.check_examples(SITE)
        cases = [
            ("home/infra/atlas", "--slurm sbatch --dry-run", "--slurm sbatch"),
            (
                "dev/latest/tutorial/01-OutputDirectories",
                "--output ./another-run",
                "--directory ./another-run",
            ),
            ("user/latest/using/docker", "$out:/results", "$out:/discarded"),
            ("user/latest/using/docker", "mpirun -np 4", "mpirun -np 2"),
            ("user/latest/using/docker", "python/laplacian.py", "cases/python/laplacian.py"),
            (
                "math/fem/elasticity/numerical-experiments",
                "--functions.omega=0.02",
                "--functions.omega=0.01",
            ),
        ]
        with tempfile.TemporaryDirectory() as folder:
            site = Path(folder)
            for page in {name for name, _, _ in cases}:
                dest = site / f"{page}.html"
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((SITE / f"{page}.html").read_bytes())
            for page, before, after in cases:
                with self.subTest(page=page, before=before):
                    path = site / f"{page}.html"
                    original = (SITE / f"{page}.html").read_text()
                    self.assertIn(before, original)
                    path.write_text(original.replace(before, after))
                    with self.assertRaises(ValueError):
                        check.check_examples(site)
                    path.write_text(original)


@unittest.skipUnless((SITE / INSTALL / "start.html").is_file(), "Build the Antora site first")
class Installation(unittest.TestCase):
    """Mutate private copies of three rendered pages after the site build."""

    def setUp(self) -> None:
        """Ensure the unmodified pages pass before testing any individual failure."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.site = Path(folder.name)
        (self.site / INSTALL).mkdir(parents=True)
        for page in ("get", "containers", "start"):
            source = INSTALL / (page + ".html")
            (self.site / source).write_bytes((SITE / source).read_bytes())
        check.check_installation(self.site)

    def test_first_simulation(self) -> None:
        """Validate all three solver invocations, their mounts and the launcher options."""
        path = self.site / INSTALL / "start.html"
        original = path.read_text()
        version = check.CATALOG["profiles"]["noble"]["package"]
        for before, after in [
            ("docker run --rm --user", "docker pull --rm --user"),
            ("apptainer exec --cleanenv", "apptainer inspect --cleanenv"),
            ("--directory /results</code>", "--directory /discarded</code>"),
            ("$out:/results", "$out:/other"),
            ("$PWD/feelppdb/", "$PWD/results/"),
            ("--solid.pc-type=lu", "--solid.pc-type=gamg"),
            ("== noble", "== trixie"),
            (f"feelpp-toolboxes-solid={version}", f"feelpp-toolboxes-solid={version}0"),
            ("--dry-run", "--bad-option"),
            ("--verbose --output", "--output"),
            ("--runtime native --slurm", "--runtime docker --slurm"),
            ("--slurm sbatch --dry-run", "--slurm sbatch"),
            ("--output ./another-run", "--directory ./another-run"),
        ]:
            with self.subTest(replacement=after):
                self.assertIn(before, original)
                path.write_text(original.replace(before, after, 1))
                with self.assertRaises(ValueError):
                    check.check_installation(self.site)

    def test_launcher_installers(self) -> None:
        """All installers must use the pinned feelpp-cli package and provide fpp."""
        path = self.site / INSTALL / "start.html"
        original = path.read_text()
        for before, after in [
            ("uv tool install", "uv pip install"),
            ("pipx install", "pipx run"),
            ("python -m pip install", "python -m pip download"),
            ("feelpp-cli==0.1.0", "feelpp-cli==0.1.1"),
            ("fpp --release 0.112.0 list", "fpp-list"),
        ]:
            with self.subTest(replacement=after):
                self.assertIn(before, original)
                path.write_text(original.replace(before, after, 1))
                with self.assertRaisesRegex(ValueError, "install-launcher"):
                    check.check_installation(self.site)

    def test_launcher_output(self) -> None:
        """An obsolete preview or prompt must fail even when the input commands are intact."""
        path = self.site / INSTALL / "start.html"
        original = path.read_text()
        for before, after in [
            ('id="list-output"', 'id="old-list"'),
            ("fpp run fluid cfd3-start", "fpp run fluid cfd3"),
            ("[y/N]", "[Y/n]"),
            ("image download needed", "image ready"),
            ("docker run --rm --pull=never", "docker run --rm --pull=always"),
            ("/work/feelppdb/", "/work/results/"),
        ]:
            with self.subTest(replacement=after):
                self.assertIn(before, original)
                path.write_text(original.replace(before, after, 1))
                with self.assertRaisesRegex(ValueError, "example output"):
                    check.check_installation(self.site)

    def test_python_package(self) -> None:
        """A longer package revision is not an exact release match."""
        path = self.site / INSTALL / "get.html"
        version = check.CATALOG["profiles"]["noble"]["package"]
        package = f"python3-feelpp={version}"
        text = path.read_text()
        self.assertIn(package, text)
        path.write_text(text.replace(package, package + "0", 1))
        with self.assertRaisesRegex(ValueError, "install_feel_debianubuntu_packages"):
            check.check_installation(self.site)

    def test_distribution_sections(self) -> None:
        """Swapping two valid Docker commands must fail despite an unchanged set of images."""
        path = self.site / INSTALL / "containers.html"
        prefix = "docker pull " + check.REGISTRY + ":"
        noble, trixie = [
            prefix + check.CATALOG["profiles"][name]["docker"] for name in ("noble", "trixie")
        ]
        text = path.read_text()
        self.assertIn(noble, text)
        self.assertIn(trixie, text)
        swapped = text.replace(noble, "TEMP_TAG", 1).replace(trixie, noble, 1)
        path.write_text(swapped.replace("TEMP_TAG", trixie, 1))
        with self.assertRaisesRegex(ValueError, "#noble"):
            check.check_installation(self.site)


if __name__ == "__main__":
    unittest.main()
