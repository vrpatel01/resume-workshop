"""The workspace: where data lives, and the demo data a fresh clone starts with."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from src import config_loader as cl

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def fake_repo(tmp_path, monkeypatch):
    """A copy of the demo data in a pretend repository, with RESUME_HOME unset."""
    shutil.copytree(REPO / "examples" / "home", tmp_path / "examples" / "home")
    monkeypatch.setattr(cl, "CODE_ROOT", tmp_path)
    monkeypatch.delenv("RESUME_HOME", raising=False)
    return tmp_path


def test_a_fresh_clone_gets_a_workspace_made_of_demo_data(fake_repo, capsys):
    home = cl.get_project_root()
    assert home == fake_repo / "workspace"
    assert (home / "config" / "profile.yaml").is_file()
    assert (home / "data" / "resumes" / "MASTER_SOURCE.md").is_file()
    assert cl.is_demo(home)
    assert cl.load_profile().full_name == "Ada Example"
    assert "demo data" in capsys.readouterr().err


def test_an_existing_workspace_is_never_touched(fake_repo):
    ws = fake_repo / "workspace"
    (ws / "config").mkdir(parents=True)
    (ws / "config" / "profile.yaml").write_text("personal:\n  first_name: Real\n  last_name: Person\n", encoding="utf-8")
    assert cl.get_project_root() == ws
    assert not cl.is_demo(ws)
    assert cl.load_profile().full_name == "Real Person"
    assert not (ws / "data").exists()


def test_resume_home_wins_and_creates_nothing(fake_repo, tmp_path, monkeypatch):
    other = tmp_path / "elsewhere"
    monkeypatch.setenv("RESUME_HOME", str(other))
    assert cl.get_project_root() == other
    assert not (fake_repo / "workspace").exists()


def test_the_demo_data_builds_every_demo_resume_with_the_real_checks(tmp_path):
    demo = REPO / "examples" / "home"
    flavors = sorted((demo / "data" / "resumes" / "flavors").glob("*.md"))
    assert flavors
    for flavor in flavors:
        out = tmp_path / (flavor.stem + ".pdf")
        done = subprocess.run([sys.executable, "-X", "utf8", "-m", "src.resume.build_flavor", str(flavor), "-o", str(out)],
                              cwd=REPO, capture_output=True, text=True, encoding="utf-8",
                              env={**os.environ, "RESUME_HOME": str(demo)})
        assert done.returncode == 0, done.stdout[-600:]
        assert out.is_file()
