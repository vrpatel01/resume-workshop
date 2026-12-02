"""Resume positioning — tailor the base resume to a specific opportunity.

The *content decisions* (what to rewrite, which language to mirror) are made by
the AI assistant. This module is the deterministic toolkit around that:
load the base resume, surface target keywords and skill gaps, verify the result
stays truthful, and save + link a variant to its opportunity.
"""

from __future__ import annotations

import re
from pathlib import Path

from .emphasis import plain_emphasis
from .parser import extract_skills, find_resume_file, parse_resume
from .updater import ResumeDocument

_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?%?")
# Bare 4-digit years (dates) aren't claims that need to trace to a cited metric.
_YEAR_RE = re.compile(r"^(19|20)\d{2}$")


class TruthfulnessError(Exception):
    """Raised when a resume variant claims a skill not in the verified skills list."""


def load_base_resume(data_dir: str | None = None) -> ResumeDocument | None:
    """Find and parse the base resume into a ResumeDocument, or None if absent."""
    path = find_resume_file(data_dir)
    if not path:
        return None
    return ResumeDocument.parse(parse_resume(path))


def target_keywords(opportunity) -> list[str]:
    """Skills/keywords the target cares about, from its JD text and role title."""
    blob = f"{opportunity.role_title}\n{opportunity.jd_text}"
    return extract_skills(blob)


def skill_gap(profile_skills: list[str], target_kws: list[str]) -> dict:
    """Compare what the target wants against what the profile has.

    Returns {"matched": [...], "missing": [...]} (case-insensitive).
    `missing` skills must NOT be added to the resume — they flag honest gaps
    to address in outreach or upskilling, not resume padding.
    """
    have = {s.strip().lower() for s in profile_skills if s.strip()}
    matched, missing = [], []
    for kw in target_kws:
        (matched if kw.strip().lower() in have else missing).append(kw)
    return {"matched": matched, "missing": missing}


def verify_truthful(doc: ResumeDocument, profile_skills: list[str]) -> list[str]:
    """Return skills present in the resume's Skills section but NOT in the profile.

    A non-empty result means the tailored resume may be overclaiming — the
    caller should warn or block. Heuristic: scans the resolved "Skills" section.

    Lines are typically "Group Label: item, item, item" (per engine-guide.md's
    flavor format), sometimes with a parenthetical elaboration on one item
    ("AWS (EC2, ECR)"). The label prefix and any parentheticals are stripped
    from the whole line *before* splitting on commas — stripping per-token
    after the split breaks on exactly this pattern, since the parenthetical's
    own commas get treated as item separators too. A "Certifications &
    Courses:" line is skipped entirely since certification names aren't
    skills and were never meant to be checked against this list.

    Not every flag here is equally concerning — see is_blocking_flag().
    """
    have = {s.strip().lower() for s in profile_skills if s.strip()}
    key = doc._resolve("Skills") or doc._resolve("Technical Skills")
    if not key:
        return []

    claimed: list[str] = []
    for line in doc.sections[key]:
        cleaned = plain_emphasis(line.lstrip("-• ")).strip()
        if cleaned.startswith("#"):
            continue
        if cleaned.lower().startswith("certifications"):
            continue
        if ":" in cleaned:
            _, _, cleaned = cleaned.partition(":")
        cleaned = re.sub(r"\([^)]*\)", "", cleaned)
        for part in cleaned.split(","):
            token = part.strip().rstrip(".").strip()
            if token:
                claimed.append(token)

    return [c for c in claimed if c.lower() not in have]


def is_blocking_flag(flag: str) -> bool:
    """Decide whether a verify_truthful() flag is worth hard-blocking on.

    A bare single-word claim ("SQL", "JavaScript", "React") is exactly the
    shape of the two real incidents this gate has already had -- an invented
    or stale atomic skill name. A multi-word descriptive phrase ("JWT session
    design", "security code review") is expected, documented false-positive
    territory (engine-guide.md) that needs a human's judgment, not an
    automatic block, since capability rows legitimately mix short
    descriptions with tool names.
    """
    return " " not in flag.strip()


def check_metrics_traceable(doc: ResumeDocument, master_source_text: str) -> list[str]:
    """Return numbers claimed in Experience/Project bullets that don't appear
    anywhere in MASTER_SOURCE.md's text.

    This is a coarse, whole-document check (not per-bullet provenance) — it
    catches outright invented numbers, but a number that's real elsewhere in
    the source for an unrelated fact would pass. Precise per-bullet provenance
    needs each bullet to cite its source bullet ID; see the bullet-variant
    library work for that.
    """
    source_numbers = {m.group() for m in _NUMBER_RE.finditer(master_source_text)}
    unverified: list[str] = []
    for section_name in ("Professional Experience", "Projects"):
        key = doc._resolve(section_name)
        if not key:
            continue
        for line in doc.sections[key]:
            if not line.lstrip().startswith(("-", "•")):
                continue
            for m in _NUMBER_RE.finditer(line):
                num = m.group()
                if _YEAR_RE.match(num):
                    continue
                if num not in source_numbers and num not in unverified:
                    unverified.append(num)
    return unverified


def save_variant(
    doc: ResumeDocument,
    opportunity,
    output_dir: str | None = None,
    db=None,
    force: bool = False,
) -> str:
    """Render the tailored resume to PDF and (optionally) link it to the opportunity.

    Output filename: {company}_{role}.pdf (sanitized). If `db` is provided, the
    opportunity's resume_variant_path is updated.

    Runs verify_truthful() before saving, every time — this used to be a
    convention callers had to remember (and one caller, the auto-apply engine,
    didn't), which is exactly how an unevidenced skill slipped through once
    already. Raises TruthfulnessError on any *blocking* flag (see
    is_blocking_flag — bare single-word claims, the shape of the real past
    incidents) unless `force=True`; multi-word flags are still returned by
    verify_truthful() for review but don't block the save on their own.
    """
    from src.config_loader import load_profile

    flags = verify_truthful(doc, load_profile().skills)
    blocking = [f for f in flags if is_blocking_flag(f)]
    if blocking and not force:
        raise TruthfulnessError(
            f"Refusing to save: unverified skills claimed in Skills section: {blocking}. "
            "Remove them, or if genuinely evidenced add them to config/profile.yaml + "
            "MASTER_SOURCE.md §9 first, then retry. Pass force=True only once you've "
            "manually confirmed this is a false positive."
        )

    # Employer, title and dates must match the source: a wrong one is a fabrication, not a style choice.
    from src.config_loader import get_project_root
    from src.resume import drift
    master = get_project_root() / "data" / "resumes" / "MASTER_SOURCE.md"
    if master.exists() and not force:
        identity = drift.check_identity(doc, master.read_text(encoding="utf-8"))
        if identity:
            raise TruthfulnessError(
                "Refusing to save: identity drift against MASTER_SOURCE.md: "
                + "; ".join(f.detail for f in identity) + ". Fix the resume, or pass force=True only once "
                "you've manually confirmed this is a false positive."
            )

    def _slug(text: str) -> str:
        keep = "".join(c if c.isalnum() or c in " -_" else "" for c in text)
        return "_".join(keep.split()).strip("_") or "resume"

    filename = f"{_slug(opportunity.company)}_{_slug(opportunity.role_title)}.pdf"
    from src.config_loader import get_project_root as _home
    out_path = str((Path(output_dir) if output_dir else _home() / "data" / "tailored") / filename)
    doc.to_pdf(out_path)

    if db is not None and getattr(opportunity, "id", None):
        db.set_resume_variant(opportunity.id, out_path)
    return out_path
