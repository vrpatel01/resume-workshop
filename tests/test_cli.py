"""The command line other projects use instead of importing the engine (src/resume/cli.py). Runs against the demo data home."""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

from src.config_loader import get_project_root
from src.resume import cli, panel_gate


def run(*argv: str, stdin: str = "") -> dict:
    out = io.StringIO()
    old = sys.stdin
    sys.stdin = io.StringIO(stdin)
    try:
        with contextlib.redirect_stdout(out):
            code = cli.main(list(argv))
    finally:
        sys.stdin = old
    assert code == 0
    return json.loads(out.getvalue().strip().splitlines()[-1])


class TestCli(unittest.TestCase):
    def flavor_names(self) -> list[str]:
        prefix = panel_gate.load_profile().file_prefix
        return sorted(p.stem.removeprefix(prefix) for p in panel_gate.flavors_dir().glob(f"{prefix}*.md"))

    def test_flavor_path_uses_the_profile_prefix(self):
        r = run("flavor-path", "Anything")
        self.assertEqual(Path(r["path"]), get_project_root() / "data" / "resumes" / "flavors" / "Ada_Example_Anything.md")

    def test_panel_status_matches_the_library_call(self):
        names = self.flavor_names()
        self.assertTrue(names, "the demo data should hold at least one flavor")
        for name in names:
            state, why = panel_gate.status(name)
            self.assertEqual(run("panel-status", name), {"state": state, "why": why})

    def test_an_unknown_flavor_is_never(self):
        self.assertEqual(run("panel-status", "NoSuchFlavor")["state"], "never")

    def test_stale_variants_is_a_list(self):
        self.assertIsInstance(run("stale-variants")["stale"], list)

    def test_drift_flavors_reports_every_flavor_and_the_master_employers(self):
        r = run("drift-flavors")
        self.assertEqual(r["checked"], len(self.flavor_names()))
        self.assertEqual(set(r["identity"]), set(r["temporal"]))
        self.assertTrue(r["master_companies"])

    def test_outbound_check_flags_an_unsupported_number_and_passes_a_neutral_line(self):
        r = run("outbound-check", stdin=json.dumps({"texts": ["Hi, thanks for connecting. Would you be open to referring me?",
                                                            "I have 25 years of experience building Python services."]}))
        self.assertTrue(r["flags"])
        self.assertTrue(all({"kind", "text", "detail", "blocking"} <= set(f) for f in r["flags"]))
        self.assertFalse([f for f in r["flags"] if f["text"].startswith("Hi, thanks")])


if __name__ == "__main__":
    unittest.main()
