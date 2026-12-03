"""Refuses a commit or push that would publish personal data.

    python scripts/check_no_personal_data.py                 check what git would commit or has committed
    python scripts/check_no_personal_data.py --install-hook  run this check automatically before every commit and push

This repository is public; the owner's real data lives in workspace/ (ignored by git). This script is the second lock behind
`.gitignore`. It checks every file git tracks or would add (`git ls-files --cached --others --exclude-standard`):

  1. Structure: nothing under workspace/, no PDF/Word/zip files, no profile.yaml outside examples/, no oversized files.
  2. Content: the private terms (the name, email, phone, employer and links in workspace/config/profile.yaml, plus any lines in
     workspace/.private-terms.txt), any email address outside the allowed domains, phone-like numbers, and secret-looking tokens.
  3. Deliberately public strings (for example this repository's own URL) are listed, one per line, in
     workspace/.public-allowed.txt; exactly those strings are ignored, everything else on the line is still checked.
  4. History: every commit's author and committer email must be an allowed (no-reply or example) address.

It reports file, line and the kind of problem. It never prints the matched value, so its output is safe to paste into a log.
Exit status 0 means clean, 1 means a problem was found.
"""
from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO_MARKER = ".demo-data"
ALLOWED_EXACT = {"noreply@github.com"}   # the committer GitHub itself records for commits made in its web interface
ALLOWED_EMAIL = re.compile(r"@(example\.(org|com|net)|[\w.-]+\.(test|invalid|example)|users\.noreply\.github\.com|noreply\.github\.com|noreply\.anthropic\.com|anthropic\.com)$", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<![\w.])\+\d{1,3}[ -]?\d[\d -]{7,}\d(?![\w])")
SECRETS = (
    ("a GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}")),
    ("an AWS key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("an API key", re.compile(r"\bsk-[A-Za-z0-9]{20,}")),
)
BLOCKED_SUFFIXES = {".pdf", ".docx", ".doc", ".zip", ".7z", ".rar", ".db", ".sqlite", ".pem", ".key", ".p12", ".pfx"}
MAX_BYTES = 1_500_000
# images allowed in docs/screenshots/ only: suffix -> (first bytes, size cap)
IMAGE_KINDS = {".png": (bytes([137]) + b"PNG", 600_000), ".gif": (b"GIF8", 2_000_000)}


@dataclass(frozen=True)
class Finding:
    where: str
    what: str

    def __str__(self) -> str:
        return f"{self.where}: {self.what}"


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return done.stdout if done.returncode == 0 else ""


def candidate_files(root: Path) -> list[str]:
    """Paths git tracks or would add (so a file is checked before it is ever staged), as repository-relative posix paths."""
    out = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    return sorted({p for p in out.split("\0") if p})


def private_terms(root: Path) -> list[tuple[str, str]]:
    """(kind, term) pairs taken from the owner's real workspace. Empty when the workspace is the demo or absent."""
    ws = root / "workspace"
    if not ws.is_dir() or (ws / DEMO_MARKER).exists():
        return []
    terms: list[tuple[str, str]] = []
    profile = ws / "config" / "profile.yaml"
    if profile.is_file():
        import yaml
        data = yaml.safe_load(profile.read_text(encoding="utf-8")) or {}
        personal, professional = data.get("personal") or {}, data.get("professional") or {}
        first, last = str(personal.get("first_name") or ""), str(personal.get("last_name") or "")
        for kind, value in (("name", first), ("name", last), ("name", f"{first} {last}"), ("name", f"{first}_{last}"),
                            ("email", personal.get("email")), ("employer", professional.get("current_company")),
                            ("link", personal.get("linkedin_url")), ("link", personal.get("github_url")),
                            ("link", personal.get("portfolio_url"))):
            value = re.sub(r"^https?://(www\.)?", "", str(value or "")).strip().rstrip("/")
            if len(value) >= 4:
                terms.append((kind, value))
        for entry in data.get("education") or []:
            if isinstance(entry, dict):
                for key in ("university", "gpa"):
                    value = str(entry.get(key) or "").strip()
                    if len(value) >= 4:
                        terms.append(("education", value))
        for cert in data.get("certifications") or []:
            value = str(cert.get("name") if isinstance(cert, dict) else cert or "").strip()
            if len(value) >= 4:
                terms.append(("certification", value))
        digits = re.sub(r"\D", "", str(personal.get("phone") or ""))
        if len(digits) >= 8:
            terms.append(("phone", digits[-10:]))
    extra = ws / ".private-terms.txt"
    if extra.is_file():
        for line in extra.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if len(line) >= 3 and not line.startswith("#"):
                terms.append(("private term", line))
    return terms


def _fake_phone(text: str) -> bool:
    """All zeros, or the reserved fictional 555-01xx range: obviously not a real number."""
    digits = re.sub(r"\D", "", text)
    return re.search(r"0{7,}", digits) is not None or re.search(r"5550[01]\d\d", digits) is not None


def public_allowed(root: Path) -> list[str]:
    """Exact strings the owner has marked as deliberately public (workspace/.public-allowed.txt), longest first."""
    path = root / "workspace" / ".public-allowed.txt"
    if not path.is_file():
        return []
    lines = [l.strip() for l in path.read_text(encoding="utf-8").splitlines()]
    return sorted((l for l in lines if len(l) >= 8 and not l.startswith("#")), key=len, reverse=True)


def _is_text(raw: bytes) -> bool:
    return b"\0" not in raw[:4096]


def scan(root: Path, files: list[str] | None = None, terms: list[tuple[str, str]] | None = None) -> list[Finding]:
    files = candidate_files(root) if files is None else files
    terms = private_terms(root) if terms is None else terms
    public = public_allowed(root)
    found: list[Finding] = []
    for rel in files:
        path = root / rel
        if not path.is_file():
            continue
        parts = rel.split("/")
        if parts[0] == "workspace":
            found.append(Finding(rel, "is under workspace/, which must never be published"))
            continue
        if path.suffix.lower() in BLOCKED_SUFFIXES:
            found.append(Finding(rel, f"is a {path.suffix.lower()} file (documents, archives, databases and keys are not published)"))
            continue
        if path.suffix.lower() in IMAGE_KINDS and rel.startswith("docs/screenshots/"):
            # README screenshots and the animated tour, made only from the demo data by scripts/make_screenshots.py and
            # scripts/make_slideshow.py. Pixels cannot be scanned, so the rule is: only that folder, only PNG or GIF (checked
            # by their first bytes, not just the name), and a size cap. Look at every new image before committing it.
            magic, limit = IMAGE_KINDS[path.suffix.lower()]
            if not path.read_bytes()[:4].startswith(magic):
                found.append(Finding(rel, f"does not look like a real {path.suffix.lower()[1:].upper()} image"))
            elif path.stat().st_size > limit:
                found.append(Finding(rel, f"is a screenshot larger than {limit // 1000} KB"))
            continue
        if path.name == "profile.yaml" and parts[0] != "examples":
            found.append(Finding(rel, "is a profile.yaml outside examples/"))
        if path.stat().st_size > MAX_BYTES:
            found.append(Finding(rel, f"is larger than {MAX_BYTES // 1000} KB"))
            continue
        raw = path.read_bytes()
        if not _is_text(raw):
            found.append(Finding(rel, "is a binary file"))
            continue
        for number, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), 1):
            for allowed in public:
                line = re.sub(re.escape(allowed), "", line, flags=re.I)
            low = line.lower()
            where = f"{rel}:{number}"
            for kind, term in terms:
                needle = term.lower()
                if kind == "phone":
                    if needle in re.sub(r"\D", "", line):
                        found.append(Finding(where, "contains the owner's phone number"))
                elif needle in low:
                    found.append(Finding(where, f"contains a private {kind}"))
            for match in EMAIL.finditer(line):
                if match.group(0).lower() not in ALLOWED_EXACT and not ALLOWED_EMAIL.search(match.group(0)):
                    found.append(Finding(where, "contains an email address outside the allowed domains"))
            for match in PHONE.finditer(line):
                if not _fake_phone(match.group(0)):
                    found.append(Finding(where, "contains a phone-like number"))
            for label, pattern in SECRETS:
                if pattern.search(line):
                    found.append(Finding(where, f"looks like it contains {label}"))
    return found


def check_history(root: Path) -> list[Finding]:
    """Every author and committer email in the history must be an allowed no-reply address."""
    found: list[Finding] = []
    out = _git(root, "log", "--all", "--format=%h %ae %ce")
    for line in out.splitlines():
        sha, *emails = line.split()
        for email in emails:
            if email.lower() not in ALLOWED_EXACT and not ALLOWED_EMAIL.search(email):
                found.append(Finding(f"commit {sha}", "has an author or committer email outside the allowed no-reply domains"))
                break
    return found


HOOK = """#!/bin/sh
# Installed by scripts/check_no_personal_data.py --install-hook. Stops a commit or push that would publish personal data.
cd "$(git rev-parse --show-toplevel)" || exit 1
exec python scripts/check_no_personal_data.py
"""


def install_hook(root: Path) -> None:
    hooks = root / ".git" / "hooks"
    if not hooks.is_dir():
        raise SystemExit("No .git/hooks folder: run `git init` first.")
    for name in ("pre-commit", "pre-push"):
        (hooks / name).write_text(HOOK, encoding="utf-8", newline="\n")
        try:
            (hooks / name).chmod(0o755)
        except OSError:
            pass
    print("Installed pre-commit and pre-push hooks.")


def main(argv: list[str]) -> int:
    if "--install-hook" in argv:
        install_hook(ROOT)
        return 0
    if _git(ROOT, "rev-parse", "--is-inside-work-tree").strip() != "true":
        print("Not a git repository: nothing to check yet. Run `git init`, then run this again before the first commit.")
        return 2
    findings = scan(ROOT) + check_history(ROOT)
    if findings:
        print("BLOCKED: this would publish personal data or something unsafe.\n")
        for f in findings[:60]:
            print("  -", f)
        if len(findings) > 60:
            print(f"  ... and {len(findings) - 60} more")
        print("\nFix these (or move the file into workspace/, which is ignored), then try again.")
        return 1
    print("Clean: nothing personal or unsafe found in what git would publish.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
