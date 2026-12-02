"""Bullet-variant library: pre-validate bullet phrasings once, select at build time.

Design (researched 2026-09-21, see the create-resume skill's
references/bullet-library-guide.md for the full writeup): instead of an AI
assistant re-deciding bullet wording live for every resume build -- which is
how an unevidenced skill slipped through verify_truthful() once already --
each underlying achievement in MASTER_SOURCE.md gets a small set (2-4) of
pre-authored, pre-validated phrasings ("variants"), each emphasizing a
different angle (backend / infra / leadership / genai / security / ...).
Validation (truthfulness + entailment against the cited source fact) happens
ONCE, when a variant is authored -- not on every resume that reuses it.

Building a targeted resume then becomes selection, not generation: score each
achievement's variants against the target JD's keywords, pick the best match,
and only author a new variant when no existing one fits.

Storage: a single YAML file (data/resumes/bullet_library.yaml), keyed by the
achievement IDs that already exist in MASTER_SOURCE.md (HR-1, GE-2, ...) --
no database, no new infrastructure, human-readable and git-diffable.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ANGLES = {"backend", "infra", "leadership", "genai", "security", "frontend", "data", "reliability"}
STATUSES = {"active", "stale", "superseded", "retired"}

_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?%?")
_YEAR_RE = re.compile(r"^(19|20)\d{2}$")


class LibraryError(Exception):
    """Raised for structurally invalid library data (bad angle/status, etc.)."""


def compute_hash(text: str) -> str:
    """Stable content hash: whitespace-normalized so incidental re-wrapping in
    MASTER_SOURCE.md doesn't look like a content change, but any real wording
    change does."""
    normalized = " ".join(text.split())
    return "sha256:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest()


@dataclass
class BulletVariant:
    variant_id: str
    angle: str
    text: str
    keywords: list[str] = field(default_factory=list)
    length_class: str = "standard"
    validated: bool = False
    validated_against_hash: str = ""
    validated_date: str = ""
    validation_method: str = ""
    status: str = "active"
    used_in: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.angle not in ANGLES:
            raise LibraryError(f"{self.variant_id}: unknown angle {self.angle!r} (must be one of {sorted(ANGLES)})")
        if self.status not in STATUSES:
            raise LibraryError(f"{self.variant_id}: unknown status {self.status!r} (must be one of {sorted(STATUSES)})")

    def is_stale(self, source_fact_hash: str) -> bool:
        return self.validated_against_hash != source_fact_hash

    def to_dict(self) -> dict[str, Any]:
        return {
            "variant_id": self.variant_id,
            "angle": self.angle,
            "text": self.text,
            "keywords": self.keywords,
            "length_class": self.length_class,
            "validated": self.validated,
            "validated_against_hash": self.validated_against_hash,
            "validated_date": self.validated_date,
            "validation_method": self.validation_method,
            "status": self.status,
            "used_in": self.used_in,
        }


@dataclass
class Achievement:
    achievement_id: str
    source_fact_hash: str
    variants: list[BulletVariant] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "achievement_id": self.achievement_id,
            "source_fact_hash": self.source_fact_hash,
            "variants": [v.to_dict() for v in self.variants],
        }


def _default_library() -> Path:
    from src.config_loader import get_project_root
    return get_project_root() / "data" / "resumes" / "bullet_library.yaml"


def load_library(path: str | Path | None = None) -> dict[str, Achievement]:
    """Load the library (default: the data home's bullet_library.yaml), or return {} if the file doesn't exist yet."""
    p = Path(path) if path else _default_library()
    if not p.exists():
        return {}
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    library: dict[str, Achievement] = {}
    for achievement_id, block in raw.items():
        variants = [BulletVariant(**v) for v in block.get("variants", [])]
        library[achievement_id] = Achievement(
            achievement_id=achievement_id,
            source_fact_hash=block.get("source_fact_hash", ""),
            variants=variants,
        )
    return library


def save_library(library: dict[str, Achievement], path: str | Path | None = None) -> None:
    p = Path(path) if path else _default_library()
    p.parent.mkdir(parents=True, exist_ok=True)
    raw = {aid: a.to_dict() for aid, a in library.items()}
    # Drop the redundant achievement_id key inside each block -- it's already the dict key.
    for block in raw.values():
        block.pop("achievement_id", None)
    p.write_text(yaml.dump(raw, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")


def check_staleness(library: dict[str, Achievement]) -> list[str]:
    """Return variant_ids whose validated_against_hash no longer matches their
    achievement's current source_fact_hash -- i.e. the cited MASTER_SOURCE.md
    text changed since this variant was last validated."""
    stale = []
    for achievement in library.values():
        for variant in achievement.variants:
            if variant.is_stale(achievement.source_fact_hash):
                stale.append(variant.variant_id)
    return stale


def mark_used(library: dict[str, Achievement], achievement_id: str, variant_id: str, flavor_name: str) -> None:
    """Record that `flavor_name` (e.g. a flavor MD's stem) was built using this
    variant -- the only bookkeeping find_stale_flavors() needs. Call this right
    after a variant is selected/authored for a flavor, then save_library()."""
    for variant in library[achievement_id].variants:
        if variant.variant_id == variant_id and flavor_name not in variant.used_in:
            variant.used_in.append(flavor_name)
            return


def find_stale_flavors(library: dict[str, Achievement]) -> dict[str, list[str]]:
    """Which already-built flavors used a variant that's now stale, i.e. its
    achievement's source fact in MASTER_SOURCE.md changed since validation.

    This is the "does anyone need to re-check anything after I edited a
    bullet" question -- bounded to just the flavors that actually used the
    now-stale variant, not a blanket "check everything" sweep.
    """
    result: dict[str, list[str]] = {}
    for achievement in library.values():
        for variant in achievement.variants:
            if not variant.is_stale(achievement.source_fact_hash):
                continue
            for flavor_name in variant.used_in:
                result.setdefault(flavor_name, []).append(variant.variant_id)
    return result


def check_variant_metrics_traceable(variant_text: str, source_fact_text: str) -> list[str]:
    """Precise, per-variant metric-provenance check: every number claimed in
    this ONE variant must appear verbatim in its OWN cited source fact -- not
    just somewhere in the whole document (see positioning.check_metrics_traceable
    for the coarser whole-document version used by legacy, non-library flavors).
    """
    source_numbers = {m.group() for m in _NUMBER_RE.finditer(source_fact_text)}
    unverified = []
    for m in _NUMBER_RE.finditer(variant_text):
        num = m.group()
        if _YEAR_RE.match(num):
            continue
        if num not in source_numbers and num not in unverified:
            unverified.append(num)
    return unverified


def _score_variant(variant: BulletVariant, jd_keywords: set[str], must_have: set[str]) -> tuple[float, list[str]]:
    """Weighted keyword/tag overlap: must-have JD terms count 3x. Returns
    (score, matched_terms) -- the matched list IS the explanation, always
    surfaced alongside the pick rather than silently choosing a winner."""
    tags = {variant.angle.lower()} | {k.lower() for k in variant.keywords}
    matched = sorted(tags & jd_keywords)
    score = sum(3.0 if t in must_have else 1.0 for t in matched)
    return score, matched


@dataclass
class Selection:
    achievement_id: str
    variant: BulletVariant
    score: float
    matched_keywords: list[str]
    tie_broken: bool = False


def select_variant(
    achievement: Achievement,
    jd_keywords: set[str],
    must_have: set[str] | None = None,
) -> Selection | None:
    """Pick the best-matching non-stale, active variant for this achievement.

    Returns None if every variant is stale/retired/superseded -- callers
    should treat that as "needs authoring or re-validation", not silently
    skip the achievement.
    """
    must_have = must_have or set()
    jd_keywords = {k.lower() for k in jd_keywords}
    must_have = {k.lower() for k in must_have}

    eligible = [v for v in achievement.variants if v.status == "active" and not v.is_stale(achievement.source_fact_hash)]
    if not eligible:
        return None

    scored = [(v, *_score_variant(v, jd_keywords, must_have)) for v in eligible]
    scored.sort(key=lambda t: t[1], reverse=True)
    best_variant, best_score, best_matched = scored[0]

    tie_broken = False
    if len(scored) > 1 and scored[1][1] == best_score:
        # Deterministic tie-break: stable input order (already preserved by
        # the sort above being stable), flagged so the explanation stays honest.
        tie_broken = True

    return Selection(
        achievement_id=achievement.achievement_id,
        variant=best_variant,
        score=best_score,
        matched_keywords=best_matched,
        tie_broken=tie_broken,
    )


def select_for_flavor(
    library: dict[str, Achievement],
    achievement_ids: list[str],
    jd_keywords: set[str],
    must_have: set[str] | None = None,
) -> dict[str, Selection | None]:
    """Select a variant for each requested achievement ID. A None value means
    that achievement has no eligible (active, non-stale) variant yet -- the
    caller (the create-resume workflow) needs to author one."""
    return {
        aid: select_variant(library[aid], jd_keywords, must_have) if aid in library else None
        for aid in achievement_ids
    }
