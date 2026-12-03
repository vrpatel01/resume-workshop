"""The leak guard (scripts/check_no_personal_data.py): it must catch every way personal data could reach a public repository."""
import subprocess
from pathlib import Path

import pytest

from scripts import check_no_personal_data as guard


EMAIL = "quentin.marlowe@" + "mailbox.example"
PHONE = "+44 " + "7700 900123"
TOKEN = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
GMAIL = "someone@" + "gmail.com"


def run(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    run(tmp_path, "init", "-q")
    run(tmp_path, "config", "user.email", "dev@users.noreply.github.com")
    run(tmp_path, "config", "user.name", "dev")
    (tmp_path / ".gitignore").write_text("/workspace/\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("A clean readme. Contact: dev@example.org\n", encoding="utf-8")
    return tmp_path


def real_workspace(root):
    ws = root / "workspace" / "config"
    ws.mkdir(parents=True)
    (ws / "profile.yaml").write_text(
        "personal:\n  first_name: Quentin\n  last_name: Marlowe\n  email: " + EMAIL + "\n  phone: '" + PHONE + "'\n"
        "  linkedin_url: https://www.linkedin.com/in/qmarlowe\nprofessional:\n  current_company: Brightwater Holdings\n"
        "education:\n  - {degree: B.Tech, university: Fairhaven Institute of Craft, year: 2023}\n"
        "certifications:\n  - {name: Lantern Cloud Practitioner, year: 2024}\n", encoding="utf-8")
    (root / "workspace" / ".private-terms.txt").write_text("# friends\nGwendolyn Fairweather\n", encoding="utf-8")


def kinds(findings):
    return " | ".join(str(f) for f in findings)


def test_a_clean_repository_passes(repo):
    real_workspace(repo)
    assert guard.scan(repo) == []


def test_the_workspace_is_ignored_so_its_files_are_not_even_candidates(repo):
    real_workspace(repo)
    assert not [p for p in guard.candidate_files(repo) if p.startswith("workspace/")]


def test_a_workspace_file_that_is_somehow_tracked_is_blocked(repo):
    real_workspace(repo)
    run(repo, "add", "-f", "workspace/config/profile.yaml")
    assert "workspace" in kinds(guard.scan(repo))


@pytest.mark.parametrize("line, expected", [
    ("Built by Quentin Marlowe", "private name"),
    ("write to " + EMAIL, "private email"),
    ("call " + PHONE + " any time", "phone"),
    ("call 0" + PHONE[4:] + " any time", "phone"),
    ("formerly at Brightwater Holdings", "private employer"),
    ("see linkedin.com/in/qmarlowe", "private link"),
    ("thanks to Gwendolyn Fairweather", "private term"),
    ("B.Tech, Fairhaven Institute of Craft (2023)", "private education"),
    ("certified: Lantern Cloud Practitioner", "private certification"),
])
def test_private_terms_are_found_without_printing_them(repo, line, expected):
    real_workspace(repo)
    (repo / "notes.md").write_text(line + "\n", encoding="utf-8")
    found = guard.scan(repo)
    assert expected in kinds(found)
    assert not any(secret in str(f) for f in found for secret in ("Quentin", "Marlowe", "7700", "Brightwater", "qmarlowe", "Gwendolyn"))


def test_the_demo_workspace_does_not_make_the_demo_name_a_private_term(repo):
    ws = repo / "workspace" / "config"
    ws.mkdir(parents=True)
    (ws / "profile.yaml").write_text("personal:\n  first_name: Ada\n  last_name: Example\n", encoding="utf-8")
    (repo / "workspace" / ".demo-data").write_text("demo\n", encoding="utf-8")
    (repo / "docs.md").write_text("Ada Example is the fictional person.\n", encoding="utf-8")
    assert guard.scan(repo) == []


@pytest.mark.parametrize("name, content, expected", [
    ("resume.pdf", b"%PDF-1.4", ".pdf"),
    ("backup.zip", b"PK", ".zip"),
    ("data.bin", b"\0\1\2", "binary"),
    ("sub/profile.yaml", b"skills: []\n", "profile.yaml"),
    ("mail.txt", ("reach me at " + GMAIL + "\n").encode(), "email address"),
    ("secret.txt", ("token " + TOKEN + "\n").encode(), "GitHub token"),
])
def test_unsafe_files_and_contents_are_blocked(repo, name, content, expected):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    assert expected in kinds(guard.scan(repo))


def test_demo_addresses_are_allowed(repo):
    (repo / "demo.md").write_text("ada@example.org, someone@users.noreply.github.com\n", encoding="utf-8")
    assert guard.scan(repo) == []


def test_a_commit_made_with_a_work_or_personal_email_is_blocked(repo):
    run(repo, "add", ".")
    run(repo, "-c", "user.email=me@" + "workplace.com", "commit", "-q", "-m", "x")
    assert "commit" in kinds(guard.check_history(repo))


def test_githubs_own_web_committer_address_is_allowed_but_not_its_whole_domain(repo):
    run(repo, "add", ".")
    run(repo, "-c", "user.email=noreply@github.com", "commit", "-q", "-m", "x")
    assert guard.check_history(repo) == []
    (repo / "b.md").write_text("b\n", encoding="utf-8")
    run(repo, "add", ".")
    run(repo, "-c", "user.email=" + "someone@" + "github.com", "commit", "-q", "-m", "y")
    assert "commit" in kinds(guard.check_history(repo))


def test_commits_with_a_noreply_email_pass(repo):
    run(repo, "add", ".")
    run(repo, "commit", "-q", "-m", "x")
    assert guard.check_history(repo) == []


def test_this_repository_workspace_is_ignored_by_its_own_gitignore():
    text = (Path(__file__).resolve().parents[1] / ".gitignore").read_text(encoding="utf-8")
    assert "/workspace/" in text.splitlines()


PNG = bytes([137]) + b"PNG"


def test_screenshots_are_allowed_only_as_small_pngs_in_the_screenshots_folder(repo):
    shots = repo / "docs" / "screenshots"
    shots.mkdir(parents=True)
    (shots / "ok.png").write_bytes(PNG + bytes(1000))
    assert guard.scan(repo) == []
    (shots / "big.png").write_bytes(PNG + bytes(700_000))
    assert "screenshot larger" in kinds(guard.scan(repo))
    (repo / "elsewhere.png").write_bytes(PNG + bytes(10))
    assert "elsewhere.png: is a binary file" in kinds(guard.scan(repo))


def test_the_animated_tour_is_allowed_only_as_a_real_gif_in_the_screenshots_folder(repo):
    shots = repo / "docs" / "screenshots"
    shots.mkdir(parents=True)
    (shots / "tour.gif").write_bytes(b"GIF89a" + bytes(1000))
    assert guard.scan(repo) == []
    (shots / "tour.gif").write_bytes(b"GIF89a" + bytes(2_100_000))
    assert "screenshot larger" in kinds(guard.scan(repo))
    (shots / "tour.gif").write_bytes(b"MZ-not-an-image" + bytes(100))
    assert "does not look like a real GIF" in kinds(guard.scan(repo))
    (shots / "tour.gif").unlink()
    (repo / "elsewhere.gif").write_bytes(b"GIF89a" + bytes(10))
    assert "elsewhere.gif: is a binary file" in kinds(guard.scan(repo))


def test_a_file_named_png_that_is_not_a_png_is_blocked(repo):
    shots = repo / "docs" / "screenshots"
    shots.mkdir(parents=True)
    (shots / "fake.png").write_bytes(b"%PDF-1.4 hidden document")
    assert "does not look like a real PNG" in kinds(guard.scan(repo))


def test_a_deliberately_public_string_is_ignored_but_the_rest_of_the_line_is_still_checked(repo):
    real_workspace(repo)
    (repo / "workspace" / ".public-allowed.txt").write_text("github.com/qmarlowe/project\n", encoding="utf-8")
    (repo / "a.md").write_text("Clone https://github.com/qmarlowe/project.git and see linkedin.com/in/qmarlowe\n", encoding="utf-8")
    assert "private link" in kinds(guard.scan(repo))
    (repo / "a.md").write_text("Clone https://github.com/qmarlowe/project.git\n", encoding="utf-8")
    assert guard.scan(repo) == []
