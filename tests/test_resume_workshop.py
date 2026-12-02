"""Resume Workshop server logic: the mechanical checks, composing a draft from decisions, and saving them."""

import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def serve():
    argv = sys.argv
    sys.argv = ["serve.py"]  # the module reads a port from argv at import
    try:
        spec = importlib.util.spec_from_file_location("resume_workshop_serve", ROOT / "scripts/resume_workshop/serve.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.argv = argv
    return mod

@pytest.fixture(scope="module")
def real_serve():
    """The workshop loaded against the owner's real data home: for the checks that validate the owner's own round-4 bank.
    Opt in with RESUME_REAL_HOME; otherwise these tests are skipped (the code repository holds no real data)."""
    real = os.environ.get("RESUME_REAL_HOME")
    if not real or not (Path(real) / "data/resumes/workshop/round4.json").exists():
        pytest.skip("checks the owner's real round-4 bank: set RESUME_REAL_HOME to the real data home")
    argv, previous = sys.argv, os.environ.get("RESUME_HOME")
    sys.argv = ["serve.py"]
    os.environ["RESUME_HOME"] = real
    try:
        spec = importlib.util.spec_from_file_location("resume_workshop_serve_real", ROOT / "scripts/resume_workshop/serve.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.argv = argv
        if previous is None:
            os.environ.pop("RESUME_HOME", None)
        else:
            os.environ["RESUME_HOME"] = previous
    return mod


NUMS = {"4", "5", "8", "13"}
LINT = {"tell_words": ["leveraged", "dynamic"]}


def test_check_text_flags_numbers_missing_from_master_and_overbold(serve):
    k = serve.check_text("Cut **4 hours** to **5 minutes** across **99** services with **a** and **b**", NUMS, LINT)
    assert k["bad_numbers"] == ["99"]
    assert k["bold_spans"] == 5 and k["bold_over"] and k["bold_balanced"]


def test_check_text_ignores_years_and_catches_tell_words_dashes_and_tildes(serve):
    k = serve.check_text("Leveraged a dynamic stack \u2014 since 2023 ~ 8 teams", NUMS, LINT)
    assert k["bad_numbers"] == []
    assert k["tells"] == ["leveraged", "dynamic"]
    assert set(k["patterns"]) == {"em dash", "tilde"}


def test_check_text_reports_unbalanced_bold(serve):
    assert serve.check_text("Built **a thing", NUMS, LINT)["bold_balanced"] is False


BASE = """\
Ada Example
Software Developer
me@example.com | City

## Summary
Old summary.

## Technical Skills
Languages: Python

## Professional Experience
### Software Developer, Example Corp (October 2023 \u2013 Present | Springfield, USA)
- old bullet

### Python Developer (Intern), Early Co (June 2022 \u2013 August 2022 | Springfield, USA)
- old intern bullet

## Projects
- old project

## Education
### B.Tech in CS, A University (2019 \u2013 2023)
"""


def cand(cid, text, **kw):
    return {"id": cid, "label": cid, "text": text, **kw}


@pytest.fixture
def round4():
    return {"items": [
        {"id": "summary", "group": "summary", "order": 1, "title": "Summary",
         "candidates": [cand("a", "New summary.", recommended=True)]},
        {"id": "company", "group": "company", "order": 1, "title": "Employer line",
         "candidates": [cand("a", "*Engineering on a SaaS platform*", recommended=True)]},
        {"id": "skills", "group": "skills", "order": 1, "title": "Skills",
         "candidates": [cand("a", "x", recommended=True, lines=["Languages: Python (primary), Rust", "Cloud: AWS (EC2, ECR)"])]},
        {"id": "core1", "group": "experience", "job": "example corp", "order": 1, "core": True, "title": "Core",
         "candidates": [cand("a", "Built the Python thing.", recommended=True), cand("b", "Other core wording.")]},
        {"id": "gated", "group": "experience", "job": "example corp", "order": 2, "core": True, "needs_owner": "Confirm.", "title": "Gated",
         "candidates": [cand("a", "Gated bullet.", recommended=True)]},
        {"id": "swap", "group": "experience", "job": "example corp", "order": 3, "title": "Swap-in",
         "candidates": [cand("a", "Swap bullet.", recommended=True)]},
        {"id": "proj", "group": "projects", "order": 1, "title": "Project",
         "candidates": [cand("a", "P", recommended=True, lines=[{"t": "h3", "x": "Open Shelves | FastAPI"}, {"t": "b", "x": "Designed it."}])]},
    ]}


def test_compose_puts_core_on_the_page_and_holds_back_swapins_and_owner_gated(serve, round4):
    md, rep = serve.compose_markdown(round4, {"items": {}}, BASE)
    assert "- Built the Python thing." in md
    assert "Swap bullet." not in md and "Gated bullet." not in md
    assert [x["id"] for x in rep["optional"]] == ["swap"] and [x["id"] for x in rep["owner"]] == ["gated"]
    assert "New summary." in md and "Old summary." not in md
    assert "*Engineering on a SaaS platform*" in md.split("### Software Developer, Example Corp")[1].splitlines()[1]
    assert "### Open Shelves | FastAPI\n- Designed it." in md
    assert "### B.Tech in CS, A University (2019 \u2013 2023)" in md


def test_compose_honours_explicit_choices_skips_and_custom_wording(serve, round4):
    state = {"items": {"core1": {"pick": "b"}, "swap": {"pick": "a"}, "gated": {"pick": "skip"},
                       "summary": {"pick": "custom", "text": "My own summary."}}}
    md, rep = serve.compose_markdown(round4, state, BASE)
    assert "- Other core wording." in md and "- Swap bullet." in md
    assert "Gated bullet." not in md and [x["id"] for x in rep["skipped"]] == ["gated"]
    assert "My own summary." in md and "New summary." not in md


def test_compose_without_recommendations_leaves_undecided_items_at_the_base_text(serve, round4):
    md, rep = serve.compose_markdown(round4, {"items": {}}, BASE, use_recommended=False)
    assert "Old summary." in md and "Built the Python thing." not in md
    assert {x["id"] for x in rep["pending"]} >= {"summary", "core1"}


def test_custom_project_lines_keep_their_headings(serve, round4):
    state = {"items": {"proj": {"pick": "custom", "bullets": ["### Mine | Rust", "Wrote it."]}}}
    md, _ = serve.compose_markdown(round4, state, BASE)
    assert "### Mine | Rust\n- Wrote it." in md


def test_skills_with_no_bullet_behind_them_are_reported(serve, round4):
    _, rep = serve.compose_markdown(round4, {"items": {}}, BASE)
    # Python is named in the bullet; Rust and AWS are not, and brackets do not split a skill.
    assert rep["skills_uncovered"] == ["Rust", "AWS (EC2, ECR)"]


def test_review_build_groups_selected_projects_without_enabling_the_second_one(serve, round4):
    round4["experience_projects"] = [{"heading": "Internal tools", "items": ["gated"]},
                                      {"heading": "Research platform", "items": ["core1"]}]
    flat, _ = serve.compose_markdown(round4, {"items": {}}, BASE)
    assert "#### " not in flat and "Gated bullet." not in flat
    grouped, _ = serve.compose_markdown(round4, {"items": {"gated": {"pick": "a"}, "swap": {"pick": "a"}}}, BASE)
    assert "- Swap bullet.\n#### Internal tools\n- Gated bullet.\n#### Research platform\n- Built the Python thing." in grouped
    assert grouped.count("### Software Developer, Example Corp") == 1


def test_a_multi_word_skill_needs_every_significant_word_on_the_page(serve):
    page = "Wrote the classifier for uploaded documents. Azure DevOps pipelines. Excel formula injection and path traversal fixed."
    lines = ["Cloud: Azure DevOps (CI/CD), Azure AD / MSAL, document classification",
             "Security: path traversal and Excel formula injection fixes, JWT sessions", "Certifications: Some Cert"]
    # Azure alone does not back MSAL, but 'classifier' and 'documents' back 'document classification'.
    assert serve.uncovered_skills(lines, page) == ["Azure AD / MSAL", "JWT sessions"]


def test_saved_choices_are_validated_and_written_atomically(serve, tmp_path, monkeypatch):
    monkeypatch.setattr(serve, "REVIEW", tmp_path / "review_state.json")
    out = serve.save_review({"items": {"core1": {"pick": "a", "note": "x"}}, "settings": {"draft": "round4"}})
    assert out["items"]["core1"]["pick"] == "a" and serve.load_review()["items"]["core1"]["pick"] == "a"
    for bad in ({"items": {"Bad Id!": {"pick": "a"}}}, {"items": {"ok": {"pick": "../x"}}}, {"items": []}):
        with pytest.raises(ValueError):
            serve.save_review(bad)
    assert not list(tmp_path.glob("*.tmp"))


def test_a_bad_draft_name_falls_back_instead_of_escaping_the_drafts_folder(serve, tmp_path, monkeypatch):
    monkeypatch.setattr(serve, "REVIEW", tmp_path / "review_state.json")
    out = serve.save_review({"items": {}, "settings": {"draft": "../../evil"}})
    assert out["settings"]["draft"] == "round4"


def test_next_turn_notes_round_trip_and_can_be_cleared(serve, tmp_path, monkeypatch):
    monkeypatch.setattr(serve, "ROOT", tmp_path)
    monkeypatch.setattr(serve, "ROOT", tmp_path)
    monkeypatch.setattr(serve, "NOTES", tmp_path / "data" / "resumes" / "workshop" / "owner_notes.md")
    assert serve.load_notes()["text"] == ""
    saved = serve.save_notes("Please review the backend bullets.\nKeep the shorter option.")
    assert saved["text"] == "Please review the backend bullets.\nKeep the shorter option."
    assert saved["path"] == "data/resumes/workshop/owner_notes.md"
    assert serve.load_notes()["text"] == saved["text"]
    cleared = serve.save_notes("")
    assert cleared["text"] == ""
    assert serve.NOTES.exists()


def test_next_turn_notes_reject_invalid_or_oversized_content(serve, tmp_path, monkeypatch):
    monkeypatch.setattr(serve, "NOTES", tmp_path / "owner_notes.md")
    with pytest.raises(ValueError, match="text must be a string"):
        serve.save_notes({"note": "not text"})
    with pytest.raises(ValueError, match="characters or fewer"):
        serve.save_notes("x" * (serve.MAX_NOTES_CHARS + 1))
    assert not serve.NOTES.exists()


def test_round_four_file_is_valid_and_every_number_is_in_the_master(real_serve):
    r4 = real_serve.load_round4()
    assert r4["items"], "round4.json is missing or empty"
    for item in r4["items"]:
        assert sum(1 for c in item["candidates"] if c.get("recommended")) == 1, item["id"]
        for c in item["candidates"]:
            assert c["checks"]["bad_numbers"] == [], f'{item["id"]}.{c["id"]}: {c["checks"]["bad_numbers"]}'
            assert c["checks"]["bold_balanced"], f'{item["id"]}.{c["id"]}'
            assert not c["checks"]["patterns"], f'{item["id"]}.{c["id"]}: {c["checks"]["patterns"]}'


def test_final_pass_keeps_earlier_selections_and_default_resume_unchanged(real_serve):
    import json
    before = json.loads(real_serve.ROUND4.read_text(encoding="utf-8"))
    after = real_serve.load_round4()
    state = {"items": {"title": {"pick": "custom", "text": "My existing title"},
                       "tfa": {"pick": "a"}, "screener": {"pick": "b"}}}
    for use_defaults in (True, False):
        baseline, _ = real_serve.compose_markdown(before, state, BASE, use_defaults)
        actual, _ = real_serve.compose_markdown(after, state, BASE, use_defaults)
        assert actual == baseline
    new_projects = {i["id"] for i in after["items"] if i.get("new_project")}
    _, rep = real_serve.compose_markdown(after, state, BASE)
    assert new_projects and new_projects <= {i["id"] for i in rep["owner"]}


def test_new_candidates_have_in_card_evidence_and_compose_as_displayed(real_serve):
    bank = real_serve.load_round4()
    for item in bank["items"]:
        evidence = {e["id"] for e in item["evidence"]}
        for c in item["candidates"]:
            if c.get("edition") != "final":
                continue
            assert c["src"] and set(c["src"]) <= evidence
            assert not c["checks"]["bold_over"] and not c["checks"]["tells"]
            state = {"items": {item["id"]: {"pick": c["id"]}}}
            md, report = real_serve.compose_markdown(bank, state, BASE, use_recommended=False)
            assert any(r["id"] == item["id"] and r["kind"] == "chosen" for r in report["included"])
            for line in real_serve.candidate_lines(c):
                assert line in md, (item["id"], c["id"])
            if item["group"] == "projects":
                assert "### " + c["lines"][0]["x"] in md


def test_explicitly_skipped_sections_do_not_return_as_fallbacks(real_serve):
    bank = real_serve.load_round4()
    skipped = {i["id"] for i in bank["items"] if i["group"] in ("summary", "internship", "skills")}
    md, rep = real_serve.compose_markdown(bank, {"items": {k: {"pick": "skip"} for k in skipped}}, BASE)
    assert "## Summary" not in md and "Early Co" not in md and "## Technical Skills" not in md
    assert skipped <= {r["id"] for r in rep["skipped"]}
    assert real_serve.uncovered_skills(["Applied AI: Google Gemini, LangGraph"], "Wrote the Gemini classifier.") == ["LangGraph"]
