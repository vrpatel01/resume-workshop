"""Drift checks for generated resumes: does each claim still say what the source says?

The existing gate (positioning.verify_truthful / check_metrics_traceable) catches skills the profile does not list
and numbers that appear nowhere in MASTER_SOURCE.md. It cannot see wording drift, which is where AI-touched resumes
actually go wrong: a July-September 2026 preprint (abstract read only) found subtle qualifier changes such as "led"
for "contributed to" slipped past human review more than half the time, and open-source trackers report the same
failure (ApplyPilot #55, Resume-Matcher #805, career-ops #2677). See docs/research/2026-09-29-competitive-analysis.md.

Seven deterministic checks, each returning Flags (kind, text, detail, blocking); the last three (2026-11-04, ADR-010) need no model:

  identity     employer, job title and dates of every experience heading, and the education entry, must match
               MASTER_SOURCE.md. Blocking: a wrong employer or date is a fabrication, not a style choice.
  qualifier    a bullet uses an ownership or scope word (led, owned, platform-wide, end-to-end...) or a creation verb
               (built, designed...) that the closest source fact does not use, or the source hedges (contributed,
               supported) where the bullet does not.
  unsourced    a bullet whose words do not match any source fact well enough to trace it.
  jd_import    skills the job description names that appear in the resume but nowhere in the source.
  metric_binding  a number must sit next to the same words in a source fact (digits found "somewhere" are not enough).
  temporal     a tool named under a role that ended before the tool existed. Blocking: an impossibility.
  undeclared   an Experience bullet that is neither a validated library variant nor a source line word for word. Information only: it never blocks.

Heuristics, not proofs: matching is word overlap against the source, so a paraphrase can be flagged and a clever
distortion can pass. Flags are for a human to resolve; only identity flags block by default.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .emphasis import plain_emphasis

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_STOP = set("""a an and are as at be been by for from has have in into is it its of on or that the their this to was
were with using used use via per over under after before while across also than then them they which who whom whose
i my me we our you your can could will would should may might do does did done not no yes new all any each more most
""".split())

# Words that raise the claimed level of ownership or scope. Not exhaustive; tuned on the existing flavors.
_OWNERSHIP = {"led", "lead", "leading", "owned", "owner", "spearheaded", "architected", "directed", "headed",
              "managed", "mentored", "drove", "founded", "championed", "oversaw", "orchestrated", "pioneered"}
_SCOPE = {"entire", "company-wide", "org-wide", "organization-wide", "platform-wide", "enterprise-wide",
          "single-handedly", "sole", "solely", "flawless", "flawlessly"}
_SCOPE_PHRASES = ("end to end",)
_CREATE = {"built", "created", "designed", "developed", "implemented", "shipped", "delivered", "launched",
           "engineered", "authored"}
_HEDGE = {"contributed", "assisted", "supported", "helped", "participated", "collaborated"}
_HEDGE_PHRASES = ("part of", "worked on", "worked with")

# Share of a bullet's content words found in its best source chunk. Calibrated on the 15 existing flavors (about 190
# claims): below 0.30 nothing in the source resembles the bullet; from 0.40 the match is good enough to compare wording.
UNSOURCED_BELOW = 0.30
QUALIFIER_FROM = 0.40
WINDOW_LINES = 6           # a bullet often merges several adjacent source facts, so windows are chunks too
WINDOW_STRIDE = 3


@dataclass
class Flag:
    kind: str               # identity | qualifier | unsourced | jd_import
    text: str               # the resume text concerned
    detail: str             # why it was flagged and what the source says
    blocking: bool = False

    def __str__(self) -> str:
        return f"[{self.kind}{' BLOCKING' if self.blocking else ''}] {self.detail} :: {self.text[:110]}"


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9][a-z0-9+#./-]*", text.lower())


def _stem(word: str) -> str:
    """Crude suffix strip so build/built-style variants of one word meet (good enough for overlap, not for language)."""
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def _content(text: str) -> set[str]:
    return {_stem(w) for w in _words(text) if w not in _STOP and len(w) > 2}


def _norm_date(text: str) -> str | None:
    m = re.search(r"([A-Za-z]{3,9})\.?\s+(\d{4})", text)
    if not m or m.group(1)[:3].lower() not in _MONTHS:
        return None
    return f"{m.group(1)[:3].lower()} {m.group(2)}"


def _date_range(text: str) -> tuple[str | None, str | None]:
    m = re.search(r"([A-Za-z]{3,9}\.?\s+\d{4})\s*[–—-]\s*(Present|[A-Za-z]{3,9}\.?\s+\d{4})", text)
    if not m:
        return None, None
    end = m.group(2)
    return _norm_date(m.group(1)), ("present" if end.lower() == "present" else _norm_date(end))


def _role_words(title: str) -> set[str]:
    t = re.sub(r"[^a-z0-9 ]", " ", title.lower().replace("/", " "))
    t = re.sub(r"\bengineer\b", "developer", t)          # MASTER_SOURCE section 2: either title is truthful
    return set(t.split())


def _role_problem(flavor_role: str, source_role: str) -> str | None:
    """A title may generalise ('Python/Django Developer' -> 'Software Developer') but not inflate ('Senior ...')."""
    fw, sw = _role_words(flavor_role), _role_words(source_role)
    interns = {"intern", "internship"}
    extra = fw - sw - {"software", "developer"} - interns
    if extra:
        return f"adds {sorted(extra)}, which the source title does not have"
    if (sw & interns) and not (fw & interns):
        return "drops the internship status the source records"
    return None


def _master_jobs(master: str) -> list[dict]:
    """Experience headings in MASTER_SOURCE section 4: '### 4.1 Example Corp — Software Developer | Springfield | Oct 2023 – Present'."""
    jobs = []
    for m in re.finditer(r"^###\s+4\.\d+\s+(?P<company>.+?)\s+[—-]\s+(?P<role>.+?)\s*\|(?P<rest>.*)$", master, re.M):
        start, end = _date_range(m.group("rest"))
        jobs.append({"company": m.group("company").strip(), "role": m.group("role").strip(), "start": start, "end": end})
    return jobs


def _experience_headings(doc) -> list[str]:
    key = doc._resolve("Professional Experience") or doc._resolve("Experience")
    return [plain_emphasis(l[4:].strip()) for l in doc.sections.get(key, []) if l.startswith("### ")] if key else []


def check_identity(doc, master: str) -> list[Flag]:
    flags: list[Flag] = []
    jobs = _master_jobs(master)
    for heading in _experience_headings(doc):
        job = next((j for j in jobs if j["company"].lower() in heading.lower()), None)
        if not job:
            flags.append(Flag("identity", heading, "employer is not among the experience entries in MASTER_SOURCE.md", True))
            continue
        role_part = heading[: heading.lower().index(job["company"].lower())].strip(" ,")
        problem = _role_problem(role_part, job["role"])
        if problem:
            flags.append(Flag("identity", heading, f"title '{role_part}' {problem} (source: '{job['role']}')", True))
        start, end = _date_range(heading)
        if (start, end) != (job["start"], job["end"]):
            flags.append(Flag("identity", heading,
                              f"dates {start} to {end} differ from the source's {job['start']} to {job['end']}", True))
    edu_key = doc._resolve("Education")
    for line in doc.sections.get(edu_key, []) if edu_key else []:
        if line.startswith("### "):
            heading = plain_emphasis(line[4:].strip())
            start, end = _date_range(heading)
            low = master.lower()
            inst = heading.split(",")[1].strip() if heading.count(",") >= 1 else ""
            if inst and inst.lower() not in low:
                flags.append(Flag("identity", heading, f"institution '{inst}' not found in MASTER_SOURCE.md", True))
            for d in (start, end):
                if d and d != "present" and not _date_in(d, master):
                    flags.append(Flag("identity", heading, f"education date '{d}' not found in MASTER_SOURCE.md", True))
    return flags


def _date_in(norm: str, text: str) -> bool:
    mon, year = norm.split()
    return re.search(rf"\b{mon}[a-z]*\.?\s+{year}\b", text, re.I) is not None


def _chunks(master: str, library_texts: list[str]) -> list[tuple[str, int | None]]:
    """(text, line number in master or None for a library variant): everything a claim can be traced to."""
    out: list[tuple[str, int | None]] = []
    for i, line in enumerate(master.splitlines()):
        clean = line.strip().lstrip("-*• ").strip()
        if len(clean) > 20:
            out.append((clean, i))
    singles = list(out)
    for start in range(0, max(len(singles) - 1, 1), WINDOW_STRIDE):
        group = singles[start:start + WINDOW_LINES]
        if len(group) > 1:
            out.append((" ".join(c for c, _ in group), group[0][1]))
    out.extend((t, None) for t in library_texts)
    return out


def _claim_lines(doc) -> list[tuple[str, str]]:
    """(section, text) for each bullet in Experience and Projects, and each sentence of the Summary/Profile."""
    out = []
    for name in ("Professional Experience", "Experience", "Projects"):
        key = doc._resolve(name)
        for line in doc.sections.get(key, []) if key else []:
            if line.lstrip().startswith(("-", "•")):
                out.append((name, line.lstrip("-• ").strip()))
    for name in ("Summary", "Profile"):
        key = doc._resolve(name)
        for line in doc.sections.get(key, []) if key else []:
            out.extend((name, s.strip()) for s in re.split(r"(?<=[.!?])\s+", line) if len(s.strip()) > 25)
    return out


def _has(text: str, words: set[str], phrases: tuple[str, ...] = ()) -> set[str]:
    low = text.lower().replace("end-to-end", "end to end")
    found = {w for w in words if re.search(rf"(?<![a-z0-9-]){re.escape(w)}(?![a-z0-9-])", low)}
    found |= {p for p in phrases if p in low}
    return found


def check_claims(doc, master: str, library_texts: list[str] | None = None) -> list[Flag]:
    """Qualifier drift and unsourced bullets, against the closest source fact."""
    chunks = _chunks(master, library_texts or [])
    indexed = [(text, ln, _content(text)) for text, ln in chunks]
    flags: list[Flag] = []
    for section, claim in _claim_lines(doc):
        bag = _content(claim)
        if len(bag) < 4:
            continue
        best = max(indexed, key=lambda c: (len(bag & c[2]) / len(bag), -len(c[0])))   # ties go to the tighter chunk
        overlap = len(bag & best[2]) / len(bag)
        if overlap < UNSOURCED_BELOW:
            flags.append(Flag("unsourced", claim,
                              f"no source fact resembles this (best word overlap {overlap:.0%}); trace it or cut it"))
            continue
        if overlap < QUALIFIER_FROM:
            continue                                # traced loosely: too weak a match to compare wording
        context = best[0]
        for word in sorted(_has(claim, _OWNERSHIP | _SCOPE, _SCOPE_PHRASES) - _has(context, _OWNERSHIP | _SCOPE, _SCOPE_PHRASES)):
            flags.append(Flag("qualifier", claim, f"'{word}' raises ownership or scope; the closest source fact does not say it: "
                                                  f"'{best[0][:90]}'"))
        created = _has(claim, _CREATE) - _has(context, _CREATE)
        hedged = _has(context, _HEDGE, _HEDGE_PHRASES)
        if created and hedged:
            flags.append(Flag("qualifier", claim, f"claims '{sorted(created)[0]}' but the source hedges ({sorted(hedged)[0]}): "
                                                  f"'{best[0][:90]}'"))
    return flags


def check_jd_import(doc, master: str, jd_text: str) -> list[Flag]:
    """Skills the job description names that the resume claims but the source never mentions."""
    from .parser import extract_skills
    jd = {s.lower() for s in extract_skills(jd_text)}
    if not jd:
        return []
    mine = {s.lower() for s in extract_skills(doc.to_text())}
    known = {s.lower() for s in extract_skills(master)}
    return [Flag("jd_import", s, f"'{s}' is in the job description and the resume but nowhere in MASTER_SOURCE.md")
            for s in sorted((jd & mine) - known)]


# ── model-free fidelity checks (2026-11-04, ADR-010): number binding, time travel, undeclared bullets ──────────────────────────────────────────────────────

NUMBER_WINDOW = 4                 # words either side of a number that say what it counts
MIN_SHARED = 2                    # content words the claim's number and a source's use of it must share before the number counts as the same fact
_NUMBER = re.compile(r"^\d+(?:\.\d+)?$")


def _tokens(text: str) -> list[str]:
    spaced = re.sub(r"(?<=\d)-(?=[a-z])", " ", re.sub(r"(?<=\d),(?=\d{3})", "", text.lower()))       # 10,000 is one number; '5-stage' is the number 5 and the word stage
    return [w for w in (w.strip("./-") for w in _words(spaced)) if w]                # 'tests.' at the end of a sentence is the word tests


def _is_year(tok: str) -> bool:
    return tok.isdigit() and len(tok) == 4 and tok[:2] in ("19", "20")


def _canon(word: str) -> str:
    """A word reduced so singular, plural and -ed/-ing forms of it meet: the crude stem, cut to six letters ('microservice' and 'microservices' stem differently but share 'micros')."""
    return _stem(word)[:6]


def _number_windows(text: str) -> dict[str, list[tuple[set[str], str | None]]]:
    """number -> [(the content words around that use of it, the word it counts)] for each place it is used in `text`. The counted word is the first content word right after the number."""
    toks = _tokens(text)
    out: dict[str, list[tuple[set[str], str | None]]] = {}
    for i, tok in enumerate(toks):
        if _NUMBER.match(tok) and not _is_year(tok):
            around = toks[max(0, i - NUMBER_WINDOW):i] + toks[i + 1:i + 1 + NUMBER_WINDOW]
            noun = next((_canon(w) for w in toks[i + 1:i + 4] if w not in _STOP and len(w) > 2 and not _NUMBER.match(w)), None)
            out.setdefault(tok, []).append(({_canon(w) for w in around if w not in _STOP and len(w) > 2 and not _NUMBER.match(w)}, noun))
    return out


def check_metric_binding(doc, master: str, library_texts: list[str] | None = None) -> list[Flag]:
    """A number must sit next to the same words in a source fact. `check_metrics_traceable` only asks that the digits appear somewhere, so a '5-stage pipeline' passes when the source has
    '5 minutes' about something else (a documented blind spot). Here each number's neighbouring words must overlap (MIN_SHARED) with the words around the same number in some source line."""
    source: dict[str, list[tuple[set[str], str | None]]] = {}
    for text, _ in _chunks(master, library_texts or []):
        for num, wins in _number_windows(text).items():
            source.setdefault(num, []).extend(wins)
    flags: list[Flag] = []
    for _section, claim in _claim_lines(doc):
        for num, wins in _number_windows(claim).items():
            if any(len(w & other) >= MIN_SHARED or (noun is not None and noun in other) for w, noun in wins for other, _ in source.get(num, [])):
                continue                                                          # the same words around it, or the very thing it counts is what the source counts
            where = "does not appear in the source at all" if num not in source else "appears in the source, but next to different words"
            flags.append(Flag("metric_binding", claim, f"the number {num} {where}: tie it to the fact it counts, or cut it"))
    return flags


# First public release of tools a resume might name (year, month). Deliberately short and about the AI era, where a role can predate the tool; a tool missing from this list is simply not checked.
RELEASED = {
    "chatgpt": (2022, 11), "langchain": (2022, 10), "llamaindex": (2022, 11), "gpt-4": (2023, 3), "gpt-4o": (2024, 5), "gpt-5": (2025, 8), "claude": (2023, 3), "gemini": (2023, 12),
    "llama 2": (2023, 7), "llama 3": (2024, 4), "langgraph": (2024, 1), "crewai": (2023, 12), "autogen": (2023, 9), "mcp": (2024, 11), "model context protocol": (2024, 11),
    "assistants api": (2023, 11), "bedrock": (2023, 9), "azure openai": (2021, 11), "copilot": (2021, 6), "cursor": (2023, 3), "claude code": (2025, 2), "pydantic ai": (2024, 12),
    "openai agents": (2025, 3), "vertex ai": (2021, 5), "fastapi": (2018, 12), "pgvector": (2021, 4), "databricks vector search": (2023, 12), "langsmith": (2023, 7),
}


def _jobs_with_bullets(doc) -> list[tuple[str, tuple[str | None, str | None], list[str]]]:
    key = doc._resolve("Professional Experience") or doc._resolve("Experience")
    out, current = [], None
    for line in doc.sections.get(key, []) if key else []:
        if line.startswith("### "):
            heading = plain_emphasis(line[4:].strip())
            current = (heading, _date_range(heading), [])
            out.append(current)
        elif current and line.lstrip().startswith(("-", "•")):
            current[2].append(plain_emphasis(line.lstrip("-• ").strip()))
    return out


def _month_year(norm: str | None) -> tuple[int, int] | None:
    if not norm or norm == "present":
        return None
    mon, year = norm.split()
    return int(year), _MONTHS[mon]


def check_temporal(doc) -> list[Flag]:
    """A bullet under a role that ended before a tool existed cannot honestly name it (a 2022 internship bullet naming LangGraph). Roles still running are never checked."""
    flags: list[Flag] = []
    for heading, (_start, end), bullets in _jobs_with_bullets(doc):
        ended = _month_year(end)
        if ended is None:
            continue
        for bullet in bullets:
            low = bullet.lower()
            for tool, born in RELEASED.items():
                if re.search(rf"(?<![a-z0-9]){re.escape(tool)}(?![a-z0-9])", low) and born > ended:
                    flags.append(Flag("temporal", bullet, f"names {tool} (first released {born[0]}-{born[1]:02d}) under a role that ended {ended[0]}-{ended[1]:02d}: {heading[:60]}"))
    return flags


def _plain(text: str) -> str:
    bare = re.sub(r"^[-•*]\s+", "", text.strip())                              # the list marker only: lstrip("-*") would also eat the ** of a bold id
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"^\*\*[^*]+\*\*:?\s*", "", bare).lower()).strip()


def check_undeclared(doc, master: str, library_texts: list[str] | None = None) -> list[Flag]:
    """A resume bullet must be a validated library variant or a line of MASTER_SOURCE.md word for word. A bullet that is neither was reworded by hand or by a model after the facts were
    checked (the 'a variant can select facts, never add them' rule). Only Experience bullets are checked: Projects text and Summary sentences are not library variants."""
    declared = {_plain(t) for t in (library_texts or [])} | {_plain(line) for line in master.splitlines() if len(line.strip()) > 20}
    flags: list[Flag] = []
    for section, claim in _claim_lines(doc):
        if section not in ("Professional Experience", "Experience"):
            continue                                                              # Projects bullets are free text written from the source, not library variants; Summary sentences are not bullets
        if _plain(claim) not in declared:
            flags.append(Flag("undeclared", claim, "is neither a validated library variant nor a line of the source word for word: it was reworded after the facts were checked"))
    return flags


# ── outbound text: the same fidelity rules for what you send, not only what you attach (ADR-010) ───────────────────────────────────────────────────────

_WORD_NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
_YEARS_CLAIM = re.compile(r"\b(?P<over>over|more than|nearly|almost|about|around)?\s*(?P<n>\d{1,2}|" + "|".join(_WORD_NUMBERS) + r")\+?\s+years?\b", re.I)
_GENAI_WORDS = re.compile(r"\b(genai|gen ai|generative ai|llm|llms|agentic|rag)\b", re.I)


def tenure_years(master: str, today=None) -> float:
    """How long the source says you have actually worked, in years: the months of each job in MASTER_SOURCE section 4 added up (a job still running counts to today). Two short
    internships add their months; they do not stretch the time from the first one to now. 0.0 when no job has a start date."""
    from datetime import date
    today = today or date.today()
    months = 0
    for j in _master_jobs(master):
        start = _month_year(j["start"])
        if not start:
            continue
        end = _month_year(j["end"]) or (today.year, today.month)               # 'present' (no end) runs to today
        months += max(0, (end[0] - start[0]) * 12 + (end[1] - start[1]) + 1)
    return round(months / 12, 2)


def check_outbound(text: str, master: str, library_texts: list[str] | None = None, today=None) -> list[Flag]:
    """The fidelity rules for a message you will send (a referral ask, a cover note), where nobody reads it with the source open.
      * a number must sit next to the same words in a source fact (metric_binding, as for a resume);
      * an experience claim of N years must not exceed the tenure the source supports ('over N' needs more than N): kind `tenure`;
      * N years joined to GenAI/LLM work in one sentence is flagged: the source says the GenAI work started around 2025, so '3 years of GenAI' is wrong (kind `genai_years`).
    Heuristics for a person to read, not proofs. Spelled-out numbers other than years are not checked ('a two-line summary' is a promise, not a claim)."""
    flags: list[Flag] = []
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text or "") if s.strip()]
    source: dict[str, list[tuple[set[str], str | None]]] = {}
    for chunk, _ in _chunks(master, library_texts or []):
        for num, wins in _number_windows(chunk).items():
            source.setdefault(num, []).extend(wins)
    held = tenure_years(master, today)
    for sentence in sentences:
        for num, wins in _number_windows(sentence).items():
            wins = [(w, noun) for w, noun in wins if noun != "year"]              # a count of years is judged by the tenure rule below, not as a metric
            if not wins:
                continue
            if any(len(w & other) >= MIN_SHARED or (noun is not None and noun in other) for w, noun in wins for other, _ in source.get(num, [])):
                continue
            where = "does not appear in the source at all" if num not in source else "appears in the source, but next to different words"
            flags.append(Flag("metric_binding", sentence, f"the number {num} {where}"))
        for m in _YEARS_CLAIM.finditer(sentence):
            n = int(m.group("n")) if m.group("n").isdigit() else _WORD_NUMBERS[m.group("n").lower()]
            over = (m.group("over") or "").lower() in ("over", "more than")
            if held and (n >= held if over else n > held):
                flags.append(Flag("tenure", sentence, f"claims {'over ' if over else ''}{n} years; the source supports {held:.1f} years of work"))
            if _GENAI_WORDS.search(sentence[m.end():m.end() + 90]) and not re.search(r"\b(since|started|recent|last)\b", sentence, re.I):
                flags.append(Flag("genai_years", sentence, f"joins '{m.group(0).strip()}' to GenAI work in one sentence; the source says the GenAI work started around 2025 (write '{n} years at the company, the recent ones on GenAI')"))
    return flags


def check_all(doc, master: str, *, library_texts: list[str] | None = None, jd_text: str | None = None,
              strict: bool = False) -> list[Flag]:
    """All drift flags. With strict=True, qualifier and unsourced flags block too."""
    flags = check_identity(doc, master) + check_claims(doc, master, library_texts)
    flags += check_metric_binding(doc, master, library_texts) + check_temporal(doc) + check_undeclared(doc, master, library_texts)
    if jd_text:
        flags += check_jd_import(doc, master, jd_text)
    for f in flags:
        if f.kind == "temporal":
            f.blocking = True                       # a tool that did not exist when the role ended is an impossibility, not a style choice
    if strict:
        for f in flags:
            f.blocking = f.blocking or f.kind in ("qualifier", "unsourced", "jd_import", "metric_binding")      # undeclared never blocks: it is information (a third of Experience bullets were lightly edited after validation)
    return flags


def library_texts(path=None) -> list[str]:
    """Every validated-or-not variant text in the bullet library, as extra places a claim can trace to."""
    from .bullet_library import load_library
    try:
        lib = load_library(path) if path else load_library()
    except Exception:
        return []
    return [v.text for ach in lib.values() for v in ach.variants]
