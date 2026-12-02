"""Every test runs against a throwaway copy of the fictional data home in examples/home, never against anyone's real data.

RESUME_HOME is set here, before any test module imports the code that reads it. A test that needs a different home sets its own
(monkeypatch.setenv). Acceptance checks against a real data home are opt-in: set RESUME_REAL_HOME (see test_workshop_studio.py).
"""
import atexit
import os
import shutil
import tempfile
from pathlib import Path

_EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "home"
_TMP = Path(tempfile.mkdtemp(prefix="resume-home-"))
shutil.copytree(_EXAMPLE, _TMP / "home")
atexit.register(shutil.rmtree, _TMP, ignore_errors=True)
os.environ["RESUME_HOME"] = str(_TMP / "home")
