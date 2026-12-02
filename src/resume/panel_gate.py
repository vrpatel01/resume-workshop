"""The persona-panel gate: a resume is uploaded to an application only if the panel has reviewed its current text.

`data/resumes/panel_reviews.yaml` records, per review round, the flavors it covered and a fingerprint (sha256 of the flavor file) taken
when the review's changes had been applied. A flavor passes when its current fingerprint is recorded; a flavor edited after that, or never
reviewed, does not. Recording a flavor is a deliberate step after the panel and its fixes (`record()` below),
so the gate cannot be satisfied by editing a resume.
"""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

import yaml

from src.config_loader import get_project_root, load_profile


def registry_path() -> Path:
    return get_project_root() / "data" / "resumes" / "panel_reviews.yaml"


def flavors_dir() -> Path:
    return get_project_root() / "data" / "resumes" / "flavors"


def flavor_path(flavor: str) -> Path:
    """A flavor file is named `<First>_<Last>_<flavor>.md`, the prefix coming from the profile (config/profile.yaml)."""
    return flavors_dir() / f"{load_profile().file_prefix}{flavor}.md"


def fingerprint(flavor: str) -> str:
    return hashlib.sha256(flavor_path(flavor).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load(path: Path | None = None) -> dict:
    path = path or registry_path()
    if not path.exists():
        return {"reviews": []}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {"reviews": []}


def status(flavor: str, registry: dict | None = None) -> tuple[str, str]:
    """('ok' | 'changed' | 'never', detail): was the flavor's current text reviewed by the panel?"""
    reg = registry if registry is not None else load()
    if not flavor_path(flavor).exists():
        return "never", "no such flavor file"
    now = fingerprint(flavor)
    seen = [r for r in reg.get("reviews", []) if flavor in (r.get("flavors") or {})]
    if not seen:
        return "never", "the panel has not reviewed this flavor"
    for r in seen:
        if r["flavors"][flavor] == now:
            return "ok", f"reviewed {r['date']} ({r['id']})"
    last = max(seen, key=lambda r: r["date"])
    return "changed", f"edited since the {last['date']} review ({last['id']}): run the panel again, apply its changes, then record"


def record(review_id: str, flavors: list[str], summary: str, when: str | None = None, path: Path | None = None) -> None:
    """Record that these flavors, in their current text, went through the panel and its changes were applied."""
    path = path or registry_path()
    reg = load(path)
    when = when or date.today().isoformat()
    entry = next((r for r in reg["reviews"] if r["id"] == review_id), None)
    if entry is None:
        entry = {"id": review_id, "date": when, "summary": summary, "flavors": {}}
        reg["reviews"].append(entry)
    for f in flavors:
        entry["flavors"][f] = fingerprint(f)
    path.write_text("# Persona-panel reviews: flavor -> sha256 of the file when the review's changes had been applied (src/resume/panel_gate.py)\n"
                    + yaml.safe_dump(reg, sort_keys=False, allow_unicode=True), encoding="utf-8")
