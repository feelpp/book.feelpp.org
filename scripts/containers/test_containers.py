import gzip
import json
from pathlib import Path
import tempfile
import unittest

import check_containers as check


class Audit(unittest.TestCase):
    def test_release(self):
        for oci in check.OCI:
            for cmd in ("docker pull " + oci, "apptainer pull local.sif docker://" + oci):
                self.assertEqual(list(check.findings("<pre>" + cmd + "</pre>")), [])
        for sif in check.SIFS:
            self.assertEqual(list(check.findings("<pre>apptainer pull oras://" + sif + "</pre>")), [])

    def test_legacy_and_wrapped_lines(self):
        text = "<pre>docker run \\\n   <b>feelpp/</b>feelpp-toolboxes:latest\n--config-file /feel/testcases/old.cfg</pre>"
        self.assertEqual({r[1] for r in check.findings(text)},{"old-image","data-path"})

    def test_transport(self):
        ref = check.REGISTRY + ":" + check.CATALOG["profiles"]["noble"]["docker"]
        for cmd in ["docker pull " + ref + "-sif","apptainer pull oras://" + ref,"apptainer pull docker://" + ref + "-sif"]:
            self.assertEqual(next(check.findings("<pre>"+cmd+"</pre>"))[1],"transport")

    def test_no_repository_link(self):
        self.assertEqual(list(check.findings('<a href="https://github.com/feelpp/feelpp">feelpp/feelpp</a>')),[])

    def test_detection_and_edition_filters(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            fragments=root/"pagefind/fragment"
            fragments.mkdir(parents=True)
            (root/"pagefind/pagefind-entry.json").write_text(json.dumps({"languages":{"en":{"page_count":2}}}))
            for edition in ("archive","current","unindexed"):
                (root/(edition+".html")).write_text("<nav>docker run feelpp/apps</nav><article><pre>docker run feelpp/feelpp-toolboxes</pre></article>")
                if edition!="unindexed":
                    obj={"url":"/"+edition+".html","filters":{"release":[edition]}}
                    (fragments/(edition+".pf_fragment")).write_bytes(gzip.compress(b"pagefind_dcd"+json.dumps(obj).encode()))
            before=check.audit(root)
            self.assertEqual(len(check.blockers(before)),2)
            self.assertEqual(len(before["findings"]),3)
            (root/"current.html").write_text("<article><pre>docker run feelpp/apps:latest</pre></article>")
            after=check.audit(root)
            self.assertEqual(len(set(check.blockers(after))-set(check.blockers(before))),1)
            (fragments/"archive.pf_fragment").unlink()
            with self.assertRaises(ValueError):
                check.audit(root)


if __name__ == "__main__":
    unittest.main()
