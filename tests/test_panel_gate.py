"""The persona-panel gate: a resume passes only if its current text was recorded after a panel review."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from src.resume import panel_gate as G


class TestPanelGate(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "config").mkdir()
        (self.tmp / "config" / "profile.yaml").write_text("personal:\n  first_name: Ada\n  last_name: Example\n", encoding="utf-8")
        self.flavors = self.tmp / "data" / "resumes" / "flavors"
        self.flavors.mkdir(parents=True)
        self._home = os.environ.get("RESUME_HOME")
        os.environ["RESUME_HOME"] = str(self.tmp)
        (self.flavors / "Ada_Example_X.md").write_bytes(b"one\r\ntwo\n")
        self.reg = self.tmp / "reg.yaml"

    def tearDown(self):
        if self._home is None:
            os.environ.pop("RESUME_HOME", None)
        else:
            os.environ["RESUME_HOME"] = self._home
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_flavor_file_name_comes_from_the_profile(self):
        self.assertEqual(G.flavor_path("X"), self.flavors / "Ada_Example_X.md")

    def test_never_reviewed(self):
        self.assertEqual(G.status("X", {"reviews": []})[0], "never")

    def test_recorded_then_ok(self):
        G.record("r1", ["X"], "test", when="2026-10-23", path=self.reg)
        self.assertEqual(G.status("X", G.load(self.reg))[0], "ok")

    def test_an_edit_after_the_review_fails_the_gate(self):
        G.record("r1", ["X"], "test", when="2026-10-23", path=self.reg)
        (self.flavors / "Ada_Example_X.md").write_text("one\ntwo changed\n", encoding="utf-8")
        st, why = G.status("X", G.load(self.reg))
        self.assertEqual(st, "changed")
        self.assertIn("run the panel again", why)

    def test_line_endings_do_not_count_as_an_edit(self):
        G.record("r1", ["X"], "test", when="2026-10-23", path=self.reg)
        (self.flavors / "Ada_Example_X.md").write_bytes(b"one\ntwo\n")
        self.assertEqual(G.status("X", G.load(self.reg))[0], "ok")

    def test_a_missing_flavor_is_never(self):
        self.assertEqual(G.status("Nope", {"reviews": []}), ("never", "no such flavor file"))


if __name__ == "__main__":
    unittest.main()
