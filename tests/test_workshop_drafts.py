import pytest

from scripts.resume_workshop.storage import DraftConflict, DraftStore


def test_legacy_draft_keeps_its_bytes_and_layout_survives_restart(tmp_path):
    p = tmp_path / "drafts" / "first.md"
    p.parent.mkdir()
    p.write_bytes(b"Example\r\n\r\n## Projects\r\n- Original line.\r\n")
    before = p.read_bytes()
    store = DraftStore(tmp_path)
    original = store.load("first")
    assert original["template"] == "original"
    store.set_template("first", "portfolio")
    assert DraftStore(tmp_path).load("first") == {**original, "template": "portfolio"}
    assert p.read_bytes() == before
    with pytest.raises(ValueError):
        store.set_template("first", "not-a-layout")
    assert store.load("first")["template"] == "portfolio"


def test_stale_editor_cannot_replace_newer_text_or_recreate_a_deleted_draft(tmp_path):
    store = DraftStore(tmp_path)
    old = store.save("test", "original", revision="")
    store.save("test", "new", revision=old["revision"])
    with pytest.raises(DraftConflict):
        store.save("test", "stale", revision=old["revision"])
    assert store.load("test")["md"] == "new"
    snapshots = store.history("test")
    assert store.history("test", snapshots[0]["id"])["md"] == "original"
    store.set_template("test", "technical")
    store.delete("test")
    with pytest.raises(DraftConflict):
        store.save("test", "stale", revision=old["revision"])
    store.save("test", "fresh", revision="")
    assert store.load("test")["template"] == "original"


def test_new_or_duplicate_cannot_overwrite_an_existing_name(tmp_path):
    store = DraftStore(tmp_path)
    store.save("test", "one", revision="")
    with pytest.raises(DraftConflict):
        store.save("test", "two", revision="")
    with pytest.raises(FileNotFoundError):
        store.set_template("absent", "technical")
    assert store.load("test")["md"] == "one"


def test_typography_is_per_draft_validated_and_not_lost_on_a_template_change(tmp_path):
    store = DraftStore(tmp_path)
    original = store.save("first", "Unchanged\r\n")
    options = {"margin_mm": 14, "line_height": 1.4, "body_pt": 10.5, "balance": False}
    store.set_typography("first", options, {})
    store.set_template("first", "portfolio")
    with pytest.raises(DraftConflict):
        store.set_typography("first", {}, {})
    for bad in ({"body_pt": 8}, {"line_height": float("nan")}, {"margin_mm": True}, {"balance": "false"}):
        with pytest.raises(ValueError):
            store.set_typography("first", bad, options)
    first = DraftStore(tmp_path).load("first")
    assert first["typography"] == options and first["revision"] == original["revision"] and first["template"] == "portfolio"
    store.save("copy", first["md"], revision="", template=first["template"], typography=first["typography"])
    store.set_typography("copy", {}, options)
    assert store.load("copy")["typography"] == {} and store.load("first") == first


def test_draft_remains_editable_when_a_private_layout_is_not_on_this_machine(tmp_path, monkeypatch):
    monkeypatch.setenv("RESUME_HOME", str(tmp_path))
    store = DraftStore(tmp_path)
    store.save("copied", "Unchanged text.")
    meta = store.path("copied").with_suffix(".template.json")
    meta.write_text('{"template":"custom-112233aabbcc"}')
    r = store.load("copied")
    assert r["md"] == "Unchanged text." and r["template"] == "original" and r["missing_template"] == "custom-112233aabbcc"
    assert "custom-112233aabbcc" in meta.read_text()
