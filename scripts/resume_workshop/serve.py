"""Resume Workshop: a local site to see everything the resume work has produced and to draft resumes by hand.

    python scripts/resume_workshop/serve.py [port]     # default 8731, listens on 127.0.0.1 only

What it does
  * Review: round-4 wording (data/resumes/workshop/round4.json), one achievement at a time, with the evidence behind it,
    mechanical checks, and the owner facts that would make it stronger. Decisions are saved to
    data/resumes/workshop/review_state.json and compose into a draft.
  * Shows the verified claims (MASTER_SOURCE.md), every bullet / summary / skills wording we tried, the panel
    scores and feedback, past reviews and past resume flavors (read-only).
  * Edits drafts (markdown files in data/resumes/workshop/drafts/) and renders them with the project's own engine
    (python -m src.resume.build_flavor), so the preview is the real PDF and the truthfulness checks are the real ones.
  * Saves answers to questions in data/resumes/workshop/owner_answers.json and free-form notes for the next assistant
    turn in data/resumes/workshop/owner_notes.md. Notes stay on this machine and are not sent anywhere.

Safety: binds to localhost; POSTs must come from this origin; file reads are limited to resume material
(never a folder named "private"), writes go only to data/resumes/workshop/; nothing is sent anywhere.
"""
import base64
import json
import re
import shutil
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

HERE = Path(__file__).resolve().parent
CODE_ROOT = HERE.parents[1]
if str(CODE_ROOT) not in sys.path:  # also support running this file directly from the project root
    sys.path.insert(0, str(CODE_ROOT))
from src.config_loader import get_project_root, is_demo, load_profile
from scripts.resume_workshop.rendering import SOURCES, RenderBusy, RenderService
from scripts.resume_workshop.storage import NAME_RE, DraftConflict, DraftStore, file_etag, write_atomic, write_json
from scripts.resume_workshop.template_requests import TemplateRequests, UPLOAD_BODY_LIMIT
from src.resume.custom_templates import CHOICES, KINDS, format_from_recipe
from src.resume.emphasis import plain_emphasis
from src.resume.latex_source import source_kit
from src.resume.selection import included_markdown
from src.resume.templates import DEFAULT_TEMPLATE, template_catalog

ROOT = get_project_root().resolve()
RES = ROOT / "data" / "resumes"
WS = RES / "workshop"
DRAFT_STORE = DraftStore(WS)
TEMPLATE_REQUESTS = TemplateRequests(ROOT)
DRAFTS = WS / "drafts"
HISTORY = WS / "_history"
EXPORTS = WS / "exports"
ANSWERS = WS / "owner_answers.json"
NOTES = WS / "owner_notes.md"
MAX_NOTES_CHARS = 50000
WORDING = WS / "wording.json"
ROUND4 = WS / "round4.json"
ROUND5 = WS / "round5.json"
FINAL_REPORTS = ROOT / "docs" / "research" / "resume-reviews" / "2026-12-01-wording"
REVIEW = WS / "review_state.json"
STATIC = HERE / "static"
MAX_BODY = 400 * 1024
OWNER_LOCK = threading.RLock()

SEED = {  # draft name -> current resume file
    "general": RES / "RESUME_DRAFT_general.md",
    "backend": RES / "categories" / "RESUME_cat1_backend.md",
    "genai": RES / "categories" / "RESUME_cat2_genai.md",
    "devops": RES / "categories" / "RESUME_cat3_devops.md",
}

CURATED_IDS = {"1": "screener", "2": "classifier", "3": "silent", "4": "migration", "5": "security",
               "6": "releases", "7": "datalayer", "8": "aiplatform", "9": "usage", "10": "ingestion",
               "A": "powerpoint", "B": "api"}

REVIEW_GROUPS = [
    ("bk3", "Bullets, round 3 (all 7 reviewers)"), ("bk2", "Bullets, round 2"), ("bk", "Bullets, round 1"),
    ("sm", "Summaries"), ("sk2", "Skills, round 2"), ("sk", "Skills, round 1"),
    ("rf", "Whole resume (one page)"), ("cat2", "Category resumes, round 2"), ("cat", "Category resumes, round 1"),
    ("nat", "Naturalness (language pass)"),
    ("rw", "Outside-model rewrite, blind A/B"), ("pt", "Portable-process round, blind A/B"),
]
PERSONA = {"01": "Corporate recruiter", "02": "Referrer (employee)", "03": "Engineering hiring manager",
           "04": "Senior technical interviewer", "05": "GenAI engineering lead", "06": "Resume coach (authenticity)",
           "07": "Language and voice editor"}


# ---------------------------------------------------------------- helpers
def read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def load_notes() -> dict:
    exists = NOTES.exists()
    return {
        "text": read(NOTES) if exists else "",
        "path": NOTES.relative_to(ROOT).as_posix(),
        "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(NOTES.stat().st_mtime)) if exists else "",
    }


def save_notes(text: str) -> dict:
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if len(text) > MAX_NOTES_CHARS:
        raise ValueError(f"notes must be {MAX_NOTES_CHARS} characters or fewer")

    write_atomic(NOTES, text.encode("utf-8"))
    return load_notes()


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip())


def parse_md(md: str) -> dict:
    """Parse our resume markdown: 3 header lines, then ## sections of ### / - / text lines."""
    raw = [l.rstrip() for l in included_markdown(md).split("\n")]
    head, i = [], 0
    while i < len(raw) and len(head) < 3:
        if raw[i].startswith("## "):
            break
        if raw[i].strip() and not raw[i].startswith("#"):
            head.append(raw[i].strip())
        i += 1
    sections, cur = [], None
    for l in raw[i:]:
        if l.startswith("## "):
            cur = {"name": l[3:].strip(), "lines": []}
            sections.append(cur)
        elif cur is not None and l.strip():
            if l.startswith("### "):
                cur["lines"].append({"t": "h3", "x": l[4:].strip()})
            elif l.startswith("#### "):
                cur["lines"].append({"t": "h4", "x": l[5:].strip()})
            elif l.startswith("- "):
                cur["lines"].append({"t": "b", "x": l[2:].strip()})
            else:
                cur["lines"].append({"t": "p", "x": l.strip()})
    while len(head) < 3:
        head.append("")
    return {"name": head[0], "title": head[1], "contact": head[2], "sections": sections}


def section_lines(d: dict, key: str) -> list:
    for s in d["sections"]:
        if key in s["name"].lower():
            return [x["x"] for x in s["lines"]]
    return []


def ensure_dirs():
    for p in (WS, DRAFTS, HISTORY, EXPORTS):
        p.mkdir(parents=True, exist_ok=True)
    if not any(DRAFTS.glob("*.md")):
        for name, src in SEED.items():
            if src.exists():
                shutil.copy(src, DRAFTS / f"{name}.md")


# ---------------------------------------------------------------- the bank
def parse_curated() -> dict:
    p = RES / "CURATED_BULLETS.md"
    out, cur = {}, None
    if not p.exists():
        return out
    for line in read(p).split("\n"):
        m = re.match(r"^\*\*(\d+|[AB])\.\*\* (.*)$", line)
        if m:
            cur = m.group(1)
            text = m.group(2)
            if cur in ("A", "B"):
                text = re.split(r" \((?:LG|GE)-\d", text)[0].rstrip(". ") + "."
            out[cur] = {"text": text, "notes": []}
        elif line.startswith("#"):
            cur = None
        elif cur and line.startswith("- "):
            out[cur]["notes"].append(clean_inline(line[2:]))
    return out


def clean_inline(s: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    return s.replace("**", "")


def parse_master_claims() -> list:
    p = RES / "MASTER_SOURCE.md"
    if not p.exists():
        return []
    lines = read(p).split("\n")
    claims, cur, section = [], None, ""
    start = re.compile(r"^- \*\*([A-Z]{2,4}-\d+[a-z]?)\b(.*?)\*\*\s*(.*)$")
    for l in lines:
        if l.startswith("#"):
            section = l.lstrip("# ").strip()
            cur = None
            continue
        m = start.match(l)
        if m:
            cur = {"id": m.group(1), "title": m.group(2).strip(" :·—-()"), "text": m.group(3).strip(),
                   "section": section}
            claims.append(cur)
        elif cur is not None:
            if l.startswith("- ") or not l.strip():
                cur = None
            else:
                cur["text"] += " " + l.strip()
    seen, out = set(), []
    for c in claims:
        if c["id"] in seen:
            continue
        seen.add(c["id"])
        c["text"] = clean_inline(c["text"])
        c["title"] = clean_inline(c["title"])
        out.append(c)
    return out


def library_variants() -> dict:
    p = RES / "bullet_library.yaml"
    if not p.exists():
        return {}
    try:
        import yaml
        data = yaml.safe_load(read(p)) or {}
    except Exception:
        return {}
    out = {}
    for cid, body in data.items():
        if isinstance(body, dict):
            vs = []
            for v in body.get("variants", []) or []:
                if isinstance(v, dict) and v.get("text"):
                    vs.append({"angle": v.get("angle", ""), "text": norm(str(v["text"])),
                               "status": v.get("status", ""), "validated": bool(v.get("validated"))})
            if vs:
                out[cid] = vs
    return out


def master_numbers() -> list:
    p = RES / "MASTER_SOURCE.md"
    nums = set()
    if p.exists():
        for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", read(p)):
            nums.add(m.group(0).replace(",", "").rstrip("."))
    return sorted(nums)


def all_drafts() -> dict:
    out = {}
    for f in sorted(DRAFTS.glob("*.md")):
        out[f.stem] = read(f)
    return out


def build_bank() -> dict:
    wording = json.loads(read(WORDING)) if WORDING.exists() else {}
    drafts = all_drafts()
    parsed = {n: parse_md(md) for n, md in drafts.items()}
    used = {}
    for n, d in parsed.items():
        for s in d["sections"]:
            for ln in s["lines"]:
                used.setdefault(norm(ln["x"]), []).append(n)
        used.setdefault(norm(d["title"]), []).append(n)

    def used_in(text):
        return sorted(set(used.get(norm(text), [])))

    curated = parse_curated()
    inv = {v: k for k, v in CURATED_IDS.items()}
    bullets = []
    for b in wording.get("bullets", []):
        versions = []
        if b.get("current"):
            versions.append({"label": "Current wording", "text": b["current"], "kind": "current"})
        c = curated.get(inv.get(b["id"], ""))
        if c:
            versions.append({"label": "Curated (round 3 panel)", "text": c["text"], "kind": "curated"})
        for a in b.get("alternates", []):
            versions.append({"label": a["label"], "text": a["text"], "kind": "alt", "note": a.get("note", "")})
        for v in versions:
            v["used_in"] = used_in(v["text"])
        bullets.append({"id": b["id"], "title": b["title"], "theme": b.get("theme", ""),
                        "sources": b.get("sources", []), "scores": b.get("scores", []),
                        "notes": (c or {}).get("notes", []) + b.get("notes", []), "versions": versions})

    summaries = []
    for n, d in parsed.items():
        t = " ".join(section_lines(d, "summary"))
        if t:
            summaries.append({"label": f"Current, {n} resume", "text": t, "kind": "current", "used_in": [n],
                              "scores": "", "where": d["title"]})
    for s in wording.get("summaries", []):
        s["used_in"] = used_in(s["text"])
        summaries.append(s)

    skills_blocks = []
    for n, d in parsed.items():
        lines = section_lines(d, "skill")
        if lines:
            skills_blocks.append({"label": f"Current, {n} resume", "lines": lines, "kind": "current", "scores": ""})
    skills_blocks += wording.get("skills_blocks", [])

    rows, seen = [], set()
    for blk in skills_blocks:
        for l in blk["lines"]:
            if norm(l) not in seen:
                seen.add(norm(l))
                rows.append({"text": l, "from": blk["label"]})

    bank = {
        "bullets": bullets, "summaries": summaries, "skills_blocks": skills_blocks, "skill_rows": rows,
        "skill_chips": wording.get("skill_chips", []), "other": wording.get("other", []),
        "master_claims": parse_master_claims(), "library_variants": library_variants(),
        "master_numbers": master_numbers(), "scoreboards": wording.get("scoreboards", []),
        "standing": wording.get("standing", []), "questions": list(wording.get("questions", [])),
        "lint": wording.get("lint", {}), "draft_names": sorted(drafts),
    }
    merge_round4(bank, used_in)
    return bank


# ---------------------------------------------------------------- round 4 (the review view)
BOLD_MAX = 3
NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
PATTERNS = (("\u2014", "em dash"), (" ~", "tilde"), ("not just", "'not just'"))
# The two employers the round-4 resume is built around (match words, fallback headings, labels) come from the data home:
# the "jobs" entry of data/resumes/workshop/round4.json. Nothing about a person is written in this file.
LINES_PER_PAGE = 68  # calibrated on a full one-page resume at 9.5pt on A4; the render is the real check
CHARS_PER_LINE = 108


def check_text(text: str, nums: set, lint: dict) -> dict:
    """Mechanical checks on one resume line. They catch slips; they do not replace reading the master."""
    plain = plain_emphasis(text)
    bad = []
    for n in NUM_RE.findall(plain):
        k = n.replace(",", "").rstrip(".")
        if not re.fullmatch(r"(19|20)\d\d", k) and k not in nums:
            bad.append(n)
    low = plain.lower()
    tells = [w for w in lint.get("tell_words", []) if re.search(r"\b" + re.escape(w.lower()) + r"\b", low)]
    patterns = [name for p, name in PATTERNS if p in plain]
    spans = text.count("**") // 2
    return {"words": len(plain.split()), "bad_numbers": bad, "tells": tells, "patterns": patterns,
            "bold_spans": spans, "bold_balanced": text.count("**") % 2 == 0, "bold_over": spans > BOLD_MAX}


def candidate_lines(c: dict) -> list:
    """The resume lines a candidate would add, as plain strings (a skills block or project is several)."""
    if c.get("bullets"):
        return [str(x) for x in c["bullets"]]
    if c.get("lines"):
        return [str(x["x"] if isinstance(x, dict) else x) for x in c["lines"]]
    return [str(c.get("text", ""))]


def merge_checks(lines: list, nums: set, lint: dict) -> dict:
    parts = [check_text(t, nums, lint) for t in lines if t.strip()]
    if not parts:
        return {"words": 0, "bad_numbers": [], "tells": [], "patterns": [], "bold_spans": 0, "bold_balanced": True,
                "bold_over": False, "lines": 0}
    return {"words": sum(p["words"] for p in parts),
            "bad_numbers": sorted({n for p in parts for n in p["bad_numbers"]}),
            "tells": sorted({n for p in parts for n in p["tells"]}),
            "patterns": sorted({n for p in parts for n in p["patterns"]}),
            "bold_spans": max(p["bold_spans"] for p in parts),
            "bold_balanced": all(p["bold_balanced"] for p in parts),
            "bold_over": any(p["bold_over"] for p in parts), "lines": len(parts)}


def extend_wording(bank: dict, edition: dict) -> None:
    """Append to existing decisions; never repurpose an ID or replace an earlier default."""
    existing = {it["id"]: it for it in bank["items"]}
    new_items = edition["items"]
    sources = {e["id"]: e for it in [*bank["items"], *new_items] for e in it["evidence"]}
    tones = edition["tones"]

    def prepare(it, c):
        if not re.fullmatch(r"[a-z0-9]{1,12}", c["id"]) or c["tone"] not in tones or not c.get("src"):
            raise ValueError(f"Invalid wording alternative: {it['id']}.{c['id']}")
        local = {e["id"] for e in it["evidence"]}
        for key in c["src"]:
            if key not in local:
                it["evidence"].append(sources[key])
                local.add(key)
        c["edition"] = "final"

    for key, choices in edition["alternatives"].items():
        it = existing[key]
        used = {c["id"] for c in it["candidates"]}
        for c in choices:
            if c["id"] in used or c.get("recommended"):
                raise ValueError(f"Final wording would replace an earlier choice: {key}.{c['id']}")
            prepare(it, c)
            it["candidates"].append(c)
            used.add(c["id"])
    for it in new_items:
        if it["id"] in existing or (it.get("new_project") and not it.get("needs_owner")):
            raise ValueError(f"Conflicting or ungated review item: {it['id']}")
        for c in it["candidates"]:
            prepare(it, c)
        bank["items"].append(it)
        existing[it["id"]] = it
    for q in edition.get("questions", []):
        it = existing[q["item"]]
        it.setdefault("unlock", []).append({"q": q["id"], "ask": q["q"]})
        bank.setdefault("new_questions", []).append({k: v for k, v in q.items() if k != "item"})
    bank["final_review"] = {**edition["review"], "tones": tones, "date": edition["date"]}


def load_round4() -> dict:
    if not ROUND4.exists():
        return {}
    data = json.loads(read(ROUND4))
    if ROUND5.is_file():
        extend_wording(data, json.loads(read(ROUND5)))
    nums = set(master_numbers())
    lint = json.loads(read(WORDING)).get("lint", {}) if WORDING.exists() else {}
    for item in data.get("items", []):
        for c in item.get("candidates", []):
            c["checks"] = merge_checks(candidate_lines(c), nums, lint)
    return data


def merge_round4(bank: dict, used_in) -> None:
    """Make the round-4 wording available in the Workshop's bank as well, so Add to resume and Insert work."""
    r4 = load_round4()
    if not r4:
        return
    bank["round4"] = r4
    have = {q["id"] for q in bank["questions"]}
    bank["questions"] += [q for q in r4.get("new_questions", []) if q["id"] not in have]
    by_id = {b["id"]: b for b in bank["bullets"]}
    def label_of(c):
        return ("Final wording: " if c.get("edition") == "final" else "Round 4: ") + c["label"] + (" (recommended)" if c.get("recommended") else "")

    def kind_of(c):
        return "r5" if c.get("edition") == "final" else "r4"

    for item in r4["items"]:
        group = item["group"]
        if item.get("new_project"):  # the Review card carries its evidence and explicit owner decision
            continue
        if group in ("experience", "internship"):
            target = by_id.get(item["id"])
            if target is None:
                target = {"id": item["id"], "title": item["title"], "theme": "Round 4", "sources": [], "scores": [],
                          "notes": [], "versions": []}
                bank["bullets"].append(target)
                by_id[item["id"]] = target
            fresh = []
            for c in item["candidates"]:
                if item.get("needs_owner") and c.get("edition") == "final":
                    continue
                lines = candidate_lines(c)
                for n, line in enumerate(lines, 1):
                    suffix = f" (part {n} of {len(lines)})" if len(lines) > 1 else ""
                    fresh.append({"label": label_of(c) + suffix, "text": line, "kind": kind_of(c), "note": c.get("why", ""),
                                  "used_in": used_in(line)})
            target["versions"] = fresh + target["versions"]
        elif group == "summary":
            for c in item["candidates"]:
                bank["summaries"].insert(0, {"label": label_of(c), "text": c["text"], "kind": kind_of(c),
                                             "used_in": used_in(c["text"]), "scores": "", "where": c.get("why", "")})
        elif group == "skills":
            for c in item["candidates"]:
                bank["skills_blocks"].insert(0, {"label": label_of(c), "lines": candidate_lines(c), "kind": kind_of(c),
                                                 "scores": ""})
        elif group == "projects":
            for c in item["candidates"]:
                for line in c.get("lines", []):
                    bank["other"].append({"label": label_of(c) + " (" + item["title"] + ")", "section": "Projects",
                                          "kind": line["t"], "text": line["x"]})


def load_review() -> dict:
    if REVIEW.exists():
        data = json.loads(read(REVIEW))
        if not isinstance(data, dict) or not isinstance(data.get("items"), dict):
            raise ValueError("Saved review choices could not be read; the file has not been changed.")
        return data
    return {"items": {}, "settings": {"use_recommended": True, "draft": "round4"}}


def save_review(data: dict) -> dict:
    items = data.get("items")
    if not isinstance(items, dict) or len(items) > 200:
        raise ValueError("items must be an object with at most 200 entries")
    clean = {}
    for key, v in items.items():
        if not re.fullmatch(r"[a-z0-9\-]{1,40}", str(key)) or not isinstance(v, dict):
            raise ValueError("bad item id")
        pick = v.get("pick")
        if pick is not None and not (isinstance(pick, str) and re.fullmatch(r"[a-z0-9]{1,12}", pick)):
            raise ValueError("bad pick")
        entry = {"pick": pick}
        for field in ("text", "note"):
            if isinstance(v.get(field), str):
                entry[field] = v[field][:2000]
        if isinstance(v.get("bullets"), list):
            entry["bullets"] = [str(x)[:2000] for x in v["bullets"]][:6]
        clean[key] = entry
    settings = data.get("settings") if isinstance(data.get("settings"), dict) else {}
    draft = str(settings.get("draft") or "round4")
    if not NAME_RE.match(draft) or draft.startswith("_"):
        draft = "round4"
    out = {"items": clean, "settings": {"use_recommended": bool(settings.get("use_recommended", True)), "draft": draft},
           "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    write_json(REVIEW, out)
    return out


def resolve_pick(item: dict, entry: dict, use_recommended: bool):
    """What an item contributes: (kind, lines). kind is chosen, custom, recommended, skipped, owner, optional or pending."""
    pick = entry.get("pick")
    if pick == "skip":
        return "skipped", []
    if pick == "custom":
        lines = entry.get("bullets") or ([entry["text"]] if entry.get("text", "").strip() else [])
        return ("custom", lines) if lines else ("pending", [])
    by_id = {c["id"]: c for c in item["candidates"]}
    if pick in by_id:
        return "chosen", candidate_lines(by_id[pick])
    if not use_recommended:
        return "pending", []
    if item["group"] == "experience" and not item.get("core"):
        return "optional", []
    rec = next((c for c in item["candidates"] if c.get("recommended")), None)
    if rec is None:
        return "pending", []
    if item.get("needs_owner") or rec.get("needs_owner"):
        return "owner", []
    return "recommended", candidate_lines(rec)


def estimate_lines(md_lines: list) -> int:
    total = 0
    for line in md_lines:
        plain = plain_emphasis(line)
        if line.startswith("## "):
            total += 2
        elif line.startswith(("### ", "#### ")):
            total += 2
        elif line.strip():
            total += max(1, -(-len(plain) // CHARS_PER_LINE))
    return total


def skill_tokens(lines: list) -> list:
    """Split `Group: a, b (c, d), e` rows into skills, keeping commas inside brackets."""
    out = []
    for line in lines:
        if ": " not in line or line.lower().startswith("certifications"):
            continue
        depth, cur = 0, ""
        for ch in line.split(": ", 1)[1]:
            depth += (ch == "(") - (ch == ")")
            if ch == "," and depth == 0:
                out.append(cur.strip())
                cur = ""
            else:
                cur += ch
        if cur.strip():
            out.append(cur.strip())
    return out


_SKILL_STOP = {"and", "the", "fixes", "recent", "personal", "apis", "api", "architecture", "with", "for"}


def _word_on_page(word: str, low: str) -> bool:
    """A long word counts on its first five letters (classification, classifier); a short one must match whole."""
    if len(word) >= 6:
        return re.search(r"\b" + re.escape(word[:5]), low) is not None
    return re.search(r"\b" + re.escape(word) + r"\b", low) is not None


def uncovered_skills(skill_lines: list, body_text: str) -> list:
    """Skills no bullet, summary or project on the page names: every significant word of the skill must appear."""
    low = body_text.lower()
    missing = []
    for tok in skill_tokens(skill_lines):
        base = re.sub(r"\([^)]*\)", " ", tok).lower().strip()
        if base == "google gemini":
            base = "gemini"
        words = [w for w in re.findall(r"[a-z0-9][a-z0-9.+#-]*", base) if len(w) >= 3 and w not in _SKILL_STOP]
        if words and not all(_word_on_page(w, low) for w in words):
            missing.append(tok)
    return missing


def _education_lines() -> list:
    """Fallback education heading(s) built from the profile (config/profile.yaml `education`); none when the profile has none."""
    try:
        entries = load_profile().education
    except OSError:
        return []
    lines = []
    for e in entries:
        degree = " in ".join(x for x in (e.get("degree"), e.get("field")) if x)
        head = ", ".join(x for x in (degree, e.get("university")) if x)
        if head:
            lines.append(head + (f" ({e['year']})" if e.get("year") else ""))
    return lines


def _person_name() -> str:
    """The name on a blank draft: the profile's, or a neutral placeholder."""
    try:
        return load_profile().full_name or "Your Name"
    except OSError:
        return "Your Name"


def compose_markdown(round4: dict, state: dict, base_md: str, use_recommended: bool = True) -> tuple:
    person = _person_name()
    base = parse_md(base_md) if base_md.strip() else {"name": person, "title": "", "contact": "", "sections": []}

    def base_section(key):
        for s in base["sections"]:
            if key in s["name"].lower():
                return s["lines"]
        return []

    items = sorted(round4.get("items", []), key=lambda i: i.get("order", 0))
    entries = (state or {}).get("items", {})
    report = {"included": [], "skipped": [], "owner": [], "pending": [], "optional": []}

    def lines_of(item):
        kind, lines = resolve_pick(item, entries.get(item["id"], {}), use_recommended)
        bucket = {"skipped": "skipped", "owner": "owner", "pending": "pending", "optional": "optional"}.get(kind, "included")
        report[bucket].append({"id": item["id"], "title": item["title"], "kind": kind})
        return kind, lines

    def structured(item, kind):
        """Project candidates keep their header/bullet types; everything else is bullets."""
        if kind == "chosen":
            pick = entries.get(item["id"], {}).get("pick")
            cand = next((c for c in item["candidates"] if c["id"] == pick), None)
        elif kind == "recommended":
            cand = next((c for c in item["candidates"] if c.get("recommended")), None)
        else:
            return None
        return cand["lines"] if cand and cand.get("lines") and isinstance(cand["lines"][0], dict) else None

    group = lambda g: [i for i in items if i["group"] == g]
    out = [base["name"] or person]

    title = base["title"]
    for it in group("title"):
        kind, lines = lines_of(it)
        if lines and lines[0].strip():
            title = lines[0]
    out += [title, base["contact"], ""]

    summary = " ".join(x["x"] for x in base_section("summary"))
    for it in group("summary"):
        kind, lines = lines_of(it)
        if kind == "skipped":
            summary = ""
        elif lines:
            summary = lines[0]
    if summary:
        out += ["## Summary", summary, ""]

    skills = [x["x"] for x in base_section("skill")]
    for it in group("skills"):
        kind, lines = lines_of(it)
        if kind == "skipped":
            skills = []
        elif lines:
            skills = lines
    if skills:
        out += ["## Technical Skills", *skills, ""]

    exp = base_section("experience")
    heads = [x["x"] for x in exp if x["t"] == "h3"]
    jobs = round4.get("jobs") or {}

    def job_head(slot: str, index: int) -> str:
        cfg = jobs.get(slot) or {}
        key = (cfg.get("match") or "").lower()
        found = next((h for h in heads if key and key in h.lower()), None)
        return found or cfg.get("heading") or (heads[index] if len(heads) > index else "")
    descriptor = ""
    for it in group("company"):
        kind, lines = lines_of(it)
        if lines and lines[0].strip():
            descriptor = lines[0].strip()
    out += ["## Professional Experience", "### " + job_head("main", 0)]
    if descriptor:
        out.append(descriptor)
    projects = round4.get("experience_projects", [])
    assigned = {key: p["heading"] for p in projects for key in p["items"]}
    selected = [(assigned.get(it["id"]), line) for it in group("experience") for line in lines_of(it)[1]]
    if len({project for project, _ in selected if project}) >= 2:
        out.extend("- " + line for project, line in selected if project is None)
        for project in projects:
            bullets = ["- " + line for heading, line in selected if heading == project["heading"]]
            if bullets:
                out += ["#### " + project["heading"], *bullets]
    else:
        out.extend("- " + line for _, line in selected)
    early, internship_skipped = [], False
    for it in group("internship"):
        kind, lines = lines_of(it)
        internship_skipped |= kind == "skipped"
        early.extend(lines)
    fallback = (jobs.get("early") or {}).get("fallback_bullet")
    if not early and not internship_skipped and fallback:
        early.append(fallback)
    if early:
        out += ["", "### " + job_head("early", 1), *["- " + x for x in early]]
    out.append("")

    out.append("## Projects")
    for it in group("projects"):
        kind, lines = lines_of(it)
        typed = structured(it, kind)
        if typed:
            out += [("### " if x["t"] == "h3" else "- ") + x["x"] for x in typed]
        else:
            out += [x if x.startswith("### ") else "- " + x for x in lines]
    out.append("")

    edu = base_section("education") or [{"t": "h3", "x": line} for line in _education_lines()]
    if edu:
        out += ["## Education", *[("### " if x["t"] == "h3" else "- " if x["t"] == "b" else "") + x["x"] for x in edu], ""]
    interests = base_section("interest")
    if interests:
        out += ["## Interests", *[x["x"] for x in interests], ""]

    est = estimate_lines(out)
    report["est_lines"], report["capacity"] = est, LINES_PER_PAGE
    body, in_skills = [], False
    for line in out:
        if line.startswith("## "):
            in_skills = line.lower().startswith("## technical skills")
        elif not in_skills:
            body.append(line)
    report["skills_uncovered"] = uncovered_skills(skills, " ".join(body))
    return "\n".join(out).rstrip() + "\n", report


def base_markdown(name: str) -> str:
    try:
        p = DRAFT_STORE.path(name)
    except ValueError:
        return ""
    if p.exists():
        return read(p)
    seed = SEED.get(name)
    return read(seed) if seed and seed.exists() else ""


# ---------------------------------------------------------------- files (read-only)
def allowed_file(p: Path) -> bool:
    try:
        p = p.resolve()
    except Exception:
        return False
    if p.suffix.lower() not in (".md", ".yaml"):
        return False
    if any(d.resolve() in p.parents for d in (TEMPLATE_REQUESTS.inbox, TEMPLATE_REQUESTS.catalog)):
        return False
    if any(part.lower() in ("private", "_private") for part in p.parts):
        return False  # anything under a folder named "private" in the data home is never exposed
    roots = [RES.resolve(), (ROOT / "docs" / "research").resolve(), (ROOT / "BULLET_REVIEW.md").resolve(),
             (CODE_DOCS / "resume-process-portable.md").resolve(), (CODE_DOCS / "resume-workshop-redesign.md").resolve(),
             (CODE_DOCS / "research" / "2026-11-19-resume-bullet-craft.md").resolve()]
    for r in roots:
        if p == r or (r.is_dir() and r in p.parents):
            if r.name == "research":
                rel = p.relative_to(r)
                return rel.parts[0] == "resume-reviews" or "resume" in p.name.lower()
            return True
    return False


CODE_DOCS = CODE_ROOT / "docs"   # generic guides that ship with the code; everything else lives in the data home


def rel_path(p: Path) -> str:
    """Path shown to the page: relative to the data home, or `@code/...` for a guide that ships with the code."""
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return "@code/" + p.relative_to(CODE_ROOT).as_posix()


def from_rel(rel: str) -> Path:
    return ((CODE_ROOT / rel[len("@code/"):]) if rel.startswith("@code/") else (ROOT / rel)).resolve()


def list_files() -> list:
    items = []

    def add(group, p, title=None):
        if p.exists() and allowed_file(p):
            items.append({"group": group, "title": title or p.stem.replace("_", " "),
                          "path": rel_path(p), "size": p.stat().st_size})

    add("0. Prompt for an outside model", WS / "LLM_REWRITE_PROMPT.md", "Rewrite prompt (copy and paste this)")
    add("0. Prompt for an outside model", CODE_DOCS / "resume-process-portable.md", "Process, all steps (for another harness)")
    add("0. Notes for next assistant turn", NOTES, "Your notes for the assistant")
    add("0. Workshop guides", CODE_DOCS / "resume-workshop-redesign.md", "Workshop redesign and template guide")
    for p in sorted(FINAL_REPORTS.glob("*.md")):
        add("3. Reviews: Final wording", p, p.stem.replace("-", " "))
    for n in ("MASTER_SOURCE.md", "CURATED_BULLETS.md", "bullet_library.yaml", "panel_reviews.yaml",
              "LINKEDIN_PORTFOLIO_REFRESH.md"):
        add("1. Source of truth", RES / n)
    add("1. Source of truth", ROOT / "BULLET_REVIEW.md")
    add("1. Source of truth", CODE_DOCS / "research" / "2026-11-19-resume-bullet-craft.md", "Bullet-craft research")
    add("2. Current resumes and drafts", RES / "RESUME_DRAFT_general.md", "General resume (as built)")
    for f in sorted((RES / "categories").glob("RESUME_*.md")):
        add("2. Current resumes and drafts", f)
    for f in sorted((RES / "categories" / "parked").glob("*.md")):
        add("2. Current resumes and drafts", f, f.stem.replace("_", " ") + " (parked)")
    for f in sorted(DRAFTS.glob("*.md")):
        add("2. Current resumes and drafts", f, f"Workshop draft: {f.stem}")
    rd = ROOT / "docs" / "research" / "resume-reviews" / "bullets"
    if rd.exists():
        files = sorted(rd.glob("*.md"))
        for code, label in REVIEW_GROUPS:
            for f in files:
                m = re.match(r"^2026-11-19-([a-z0-9]+)-(\d\d)-(.+)\.md$", f.name)
                if m and m.group(1) == code:
                    add("3. Reviews: " + label, f, PERSONA.get(m.group(2), m.group(3)))
        for f in files:
            if re.match(r"^2026-11-19-(bank|resume-final)", f.name):
                add("4. Banks (what the reviewers were shown)", f, f.stem.replace("2026-11-19-", ""))
        for f in files:
            if f.name in ("2026-11-19-rw-synthesis.md", "2026-11-19-pt-synthesis.md"):
                add("3. Reviews: " + ("Outside-model rewrite, blind A/B" if "rw-" in f.name else "Portable-process round, blind A/B"), f, "Synthesis (read this first)")
        nat = rd / "2026-11-19-nat-07-editor.md"
        add("3. Reviews: Naturalness (language pass)", nat, "Language and voice editor")
    for sub, label in (("2026-11-19-rewrite", "Outside-model rewrite round"), ("2026-11-19-portable", "Portable-process round")):
        for f in sorted((EXPORTS / sub).glob("*.md")):
            add("2b. Resume sets from the two outside rounds: " + label, f, f.stem.replace("_", " "))
    for f in sorted((ROOT / "docs" / "research").glob("*resume*.md")):
        if f.name != "2026-11-19-resume-bullet-craft.md":
            add("5. Research notes", f)
    for f in sorted((RES / "flavors").glob("*.md")):
        add("6. Past role-specific flavors", f, f.stem.removeprefix(load_profile().file_prefix).replace("_", " "))
    # dedupe by path (the group order above decides)
    seen, out = set(), []
    for it in items:
        if it["path"] not in seen:
            seen.add(it["path"])
            out.append(it)
    return out


# ---------------------------------------------------------------- http
class Handler(BaseHTTPRequestHandler):
    server_version = "ResumeWorkshop/2"

    def _send(self, code, body: bytes, ctype: str, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if not extra or "Cache-Control" not in extra:
            self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        try:
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True  # the browser navigated away before the response finished

    def _json(self, code, obj, extra=None):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", extra)

    def _owner_document(self, path, data=None):
        file = {"/api/notes": NOTES, "/api/answers": ANSWERS, "/api/review": REVIEW}[path]
        with OWNER_LOCK:
            tag = file_etag(file)
            if data is not None and self.headers.get("If-Match", tag) != tag:
                raise DraftConflict("This file changed since you opened it. Copy your unsaved edits, then reload to read the newer version.")
            if path == "/api/notes":
                result = load_notes() if data is None else save_notes(data.get("text"))
            elif path == "/api/review":
                result = load_review() if data is None else save_review(data)
            elif data is None:
                result = json.loads(read(file)) if file.exists() else {}
            else:
                if not isinstance(data.get("answers"), dict) or not all(isinstance(v, str) for v in data["answers"].values()):
                    raise ValueError("Expected text answers keyed by question.")
                write_json(file, data)
                result = {"saved": file.relative_to(ROOT).as_posix()}
            tag = file_etag(file) if data is not None else tag
        return self._json(200, result, {"ETag": tag})

    def _local_host(self):
        return self.headers.get("Host", "").lower() in (f"127.0.0.1:{self.server.server_port}",
                                                       f"localhost:{self.server.server_port}")

    def _body(self, limit=MAX_BODY):
        port = self.server.server_port
        if not self._local_host() or self.headers.get("Origin") not in {f"http://localhost:{port}", f"http://127.0.0.1:{port}"}:
            self._json(403, {"error": "same-origin requests only"})
            return None
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = -1
        if n <= 0 or n > limit:
            self._json(413, {"error": "body empty or too large"})
            return None
        try:
            data = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._json(400, {"error": "invalid JSON"})
            return None
        if not isinstance(data, dict):
            self._json(400, {"error": "expected a JSON object"})
            return None
        return data

    def do_GET(self):
        if not self._local_host():
            return self._json(403, {"error": "Use the local workshop address."})
        u = urlparse(self.path)
        path, q = u.path, {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if path in ("/", "/index.html"):
                return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            if path in ("/app.js", "/review.js", "/studio.js", "/template-maker.js"):
                return self._send(200, (STATIC / path[1:]).read_bytes(), "text/javascript; charset=utf-8")
            if path == "/style.css":
                return self._send(200, (STATIC / "style.css").read_bytes(), "text/css; charset=utf-8")
            sample = re.fullmatch(r"/samples/([a-z][a-z0-9-]{0,40})\.png", path)
            if sample:
                return self._send(200, self.server.renderer.thumbnail(sample[1]), "image/png",
                                  {"Cache-Control": "private, max-age=3600"})
            preview = re.fullmatch(r"/render/([0-9a-f]{32}\.pdf)", path)
            export = re.fullmatch(r"/exports/(?:templates/([a-z][a-z0-9-]{0,40})/)?([^/\\]+)\.pdf", unquote(path))
            if preview or export:
                f = (self.server.renderer.previews / preview[1] if preview else
                     self.server.renderer.export_file(export[2], export[1] or DEFAULT_TEMPLATE))
                return self._send(200, f.read_bytes(), "application/pdf", {"Content-Disposition": "inline"})
            if path == "/api/templates":
                return self._json(200, {"default": DEFAULT_TEMPLATE, "templates": template_catalog(), "sources": SOURCES,
                                       "recipe_options": CHOICES, "section_keys": KINDS})
            if path == "/api/template-requests":
                return self._json(200, TEMPLATE_REQUESTS.pending())
            request = re.fullmatch(r"/api/template-requests/([0-9a-f]{12})", path)
            if request:
                return self._json(200, TEMPLATE_REQUESTS.detail(request[1]))
            if path == "/api/bank":
                return self._json(200, build_bank())
            if path == "/api/files":
                return self._json(200, list_files())
            if path == "/api/file":
                p = from_rel(q.get("path", ""))
                if not allowed_file(p) or not p.exists():
                    return self._json(404, {"error": "not available"})
                return self._json(200, {"path": q["path"], "text": read(p)})
            if path == "/api/drafts":
                return self._json(200, DRAFT_STORE.list())
            if path == "/api/draft":
                return self._json(200, DRAFT_STORE.load(q.get("name", "")))
            if path == "/api/history":
                return self._json(200, DRAFT_STORE.history(q.get("name", ""), q.get("id")))
            if path in ("/api/notes", "/api/answers", "/api/review"):
                return self._owner_document(path)
            return self._json(404, {"error": "not found"})
        except FileNotFoundError:
            return self._json(404, {"error": "File not found."})
        except ValueError as e:
            return self._json(400, {"error": str(e)})
        except Exception as e:
            return self._json(500, {"error": f"{type(e).__name__}: {e}"})

    def do_POST(self):
        path = urlparse(self.path).path
        data = self._body(UPLOAD_BODY_LIMIT if path == "/api/template-requests" else MAX_BODY)
        if data is None:
            return
        try:
            if path == "/api/template-requests":
                return self._json(201, TEMPLATE_REQUESTS.create(data))
            action = re.fullmatch(r"/api/template-requests/([0-9a-f]{12})/(preview|save|publish|discard)", path)
            if action:
                rid, verb = action.groups()
                if verb == "discard":
                    return self._json(200, TEMPLATE_REQUESTS.discard(rid, data.get("revision")))
                if verb == "preview":
                    TEMPLATE_REQUESTS.detail(rid)
                    fmt = format_from_recipe("proposal", data.get("recipe"))
                    image = self.server.renderer.proposal_image(fmt)
                    return self._json(200, {"image": "data:image/png;base64," + base64.b64encode(image).decode("ascii")})
                return self._json(200, TEMPLATE_REQUESTS.save(rid, data.get("recipe"), data.get("revision"), publish=verb == "publish"))
            if path == "/api/latex-source":
                kit = source_kit(data.get("md"), data.get("template", DEFAULT_TEMPLATE), data.get("typography"))
                return self._send(200, kit, "application/zip", {"Content-Disposition": 'attachment; filename="resume-latex.zip"'})
            if path == "/api/draft":
                return self._json(200, DRAFT_STORE.save(data.get("name"), data.get("md"), data.get("revision"),
                                                       data.get("template"), data.get("typography")))
            if path == "/api/draft/template":
                return self._json(200, DRAFT_STORE.set_template(data.get("name"), data.get("template")))
            if path == "/api/draft/typography":
                return self._json(200, DRAFT_STORE.set_typography(data.get("name"), data.get("typography"), data.get("previous")))
            if path == "/api/draft/delete":
                return self._json(200, DRAFT_STORE.delete(data.get("name")))
            if path == "/api/render":
                return self._json(200, self.server.renderer.build(data.get("md"), data.get("export", ""),
                                                                 data.get("template", DEFAULT_TEMPLATE), data.get("typography")))
            if path == "/api/check":
                lines = data.get("lines")
                if not isinstance(lines, list) or len(lines) > 24 or not all(isinstance(x, str) for x in lines):
                    raise ValueError("lines must be a list of up to 24 strings")
                lint = json.loads(read(WORDING)).get("lint", {}) if WORDING.exists() else {}
                return self._json(200, merge_checks([x[:2000] for x in lines], set(master_numbers()), lint))
            if path == "/api/compose":
                state = data.get("state") if isinstance(data.get("state"), dict) else load_review()
                use_rec = bool(data.get("use_recommended", state.get("settings", {}).get("use_recommended", True)))
                md, report = compose_markdown(load_round4(), state, base_markdown(str(data.get("base") or "general")),
                                              use_rec)
                saved = None
                if data.get("save_as"):
                    saved = DRAFT_STORE.save(data["save_as"], md, revision=data.get("revision"))
                return self._json(200, {"md": md, "report": report, "saved": saved})
            if path in ("/api/notes", "/api/answers", "/api/review"):
                return self._owner_document(path, data)
            return self._json(404, {"error": "not found"})
        except FileNotFoundError:
            return self._json(404, {"error": "Draft not found."})
        except DraftConflict as e:
            return self._json(409, {"error": str(e)})
        except RenderBusy as e:
            return self._json(503, {"error": str(e)})
        except ValueError as e:
            return self._json(400, {"error": str(e)})
        except Exception as e:
            return self._json(500, {"error": f"{type(e).__name__}: {e}"})

    def log_message(self, fmt, *args):
        try:
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))
        except (OSError, ValueError):
            pass  # a closed terminal must not break the site


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8731
    ensure_dirs()
    with tempfile.TemporaryDirectory(prefix="resume-workshop-") as tmp, ThreadingHTTPServer(("127.0.0.1", port), Handler) as srv:
        srv.renderer = RenderService(ROOT, EXPORTS, Path(tmp))
        print(f"Resume Workshop at http://localhost:{srv.server_port}  (Ctrl+C to stop)")
        print(f"Workspace: {ROOT}")
        if is_demo(ROOT):
            print("NOTE: this workspace holds fictional DEMO data. Put your own data in it, then delete its .demo-data file.")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print("\nstopped")
