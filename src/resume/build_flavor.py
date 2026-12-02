"""Build a resume flavor MD into a verified PDF.

Usage (from this repository's root; RESUME_HOME names the data home, see src/config_loader.py):
    python -m src.resume.build_flavor "%RESUME_HOME%/data/resumes/flavors/<Flavor>.md"
    python -m src.resume.build_flavor <flavor.md> -o <out>.pdf
    python -m src.resume.build_flavor <flavor.md> --template technical

Parses the flavor, runs the truthfulness gate against config/profile.yaml and
a whole-document metric-traceability check against MASTER_SOURCE.md, renders
the PDF, then reports page count and embedded hyperlinks. Exits 1 if the PDF
exceeds --max-pages (default 1, or 2 once profile.years_of_experience passes
the one-page/two-page seniority line the create-resume skill's style-rules.md documents) or
if truthfulness flags remain -- pass --force only after manually confirming
a flag is a false positive (see engine-guide.md).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.config_loader import get_project_root, load_profile
from src.resume import drift
from src.resume import positioning as P
from src.resume.templates import DEFAULT_TEMPLATE, template_catalog
from src.resume.typography import Typography
from src.resume.updater import ResumeDocument

# style-rules.md's own calibration: one page for 0-5 years, two pages beyond.
_SENIOR_YOE_THRESHOLD = 5


def _default_max_pages() -> int:
    try:
        yoe = load_profile().years_of_experience
    except Exception:
        return 1
    return 2 if yoe > _SENIOR_YOE_THRESHOLD else 1


def main() -> int:
    # Drift messages quote master lines (arrows, dashes); a cp1252 console must not crash the build after the checks.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Build a resume flavor MD into a verified PDF.")
    ap.add_argument("flavor_md", help="Path to the flavor markdown (ResumeDocument format)")
    ap.add_argument("-o", "--output", default=None,
                    help="Output PDF path (default: <data home>/data/tailored/<flavor filename>.pdf)")
    ap.add_argument("--template", choices=[item["id"] for item in template_catalog()], default=DEFAULT_TEMPLATE,
                    help="PDF layout; does not change the draft or its verification (default: original)")
    ap.add_argument("--typography", type=json.loads, default={},
                    help="PDF settings as JSON: body_pt, margin_mm, line_height, balance (default: template settings)")
    ap.add_argument("--max-pages", type=int, default=None,
                    help="Fail if the PDF exceeds this many pages "
                         "(default: 1, or 2 if profile.years_of_experience > "
                         f"{_SENIOR_YOE_THRESHOLD})")
    ap.add_argument("--fit-pages", type=int, default=None,
                    help="Step the type down (never below about 9pt) until the PDF fits this many pages "
                         "(default: --max-pages)")
    ap.add_argument("--jd", default=None,
                    help="Path to the target job description text; flags skills it names that the resume claims "
                         "but MASTER_SOURCE.md never mentions")
    ap.add_argument("--strict", action="store_true",
                    help="Also block on qualifier drift (led/owned/end to end...), unsourced bullets and "
                         "JD-imported skills, not just employer/title/date drift")
    ap.add_argument("--force", action="store_true",
                    help="Save even if truthfulness flags remain (only after manually "
                         "confirming each flag is a false positive, per engine-guide.md)")
    args = ap.parse_args()
    try:
        typography = Typography.parse(args.typography)
    except ValueError as exc:
        ap.error(str(exc))
    max_pages = args.max_pages if args.max_pages is not None else _default_max_pages()

    flavor_path = Path(args.flavor_md)
    content = flavor_path.read_text(encoding="utf-8")
    doc = ResumeDocument.parse(content)
    print("name:", doc.name)
    print("title:", doc.title)
    print("sections:", ", ".join(doc.sections))

    profile = load_profile()
    flags = P.verify_truthful(doc, profile.skills)
    blocking_flags = [f for f in flags if P.is_blocking_flag(f)]
    print(f"\ntruthfulness flags ({len(flags)}) - review each; formatting artifacts are fine, real overclaims are not:")
    for f in flags:
        marker = " [BLOCKING]" if f in blocking_flags else ""
        print(f"  - {f}{marker}")

    master_source = get_project_root() / "data" / "resumes" / "MASTER_SOURCE.md"
    drift_blocking = []
    if master_source.exists():
        master_text = master_source.read_text(encoding="utf-8")
        unverified_numbers = P.check_metrics_traceable(doc, master_text)
        print(f"\nuntraceable numbers ({len(unverified_numbers)}) - not found anywhere in MASTER_SOURCE.md "
              "(whole-document check, not per-bullet -- verify each manually):")
        for n in unverified_numbers:
            print("  -", n)

        # Wording drift: employer/title/dates must match the source (blocking); qualifier words, unsourced
        # bullets and JD-imported skills are reviewer aids (blocking only with --strict).
        jd_text = Path(args.jd).read_text(encoding="utf-8") if args.jd else None
        drift_flags = drift.check_all(doc, master_text, library_texts=drift.library_texts(), jd_text=jd_text,
                                      strict=args.strict)
        drift_blocking = [f for f in drift_flags if f.blocking]
        print(f"\ndrift flags ({len(drift_flags)}) - does each claim still say what MASTER_SOURCE.md says? "
              "Heuristic word-overlap checks: resolve or accept each, they are not proofs:")
        for f in drift_flags:
            print(f"  - {f}")

    if (blocking_flags or drift_blocking) and not args.force:
        print(f"\nFAIL: {len(blocking_flags)} blocking skill flag(s) {blocking_flags} and "
              f"{len(drift_blocking)} blocking drift flag(s) unresolved. Fix the resume, or re-run with --force "
              "once you've manually confirmed each is a false positive.")
        return 1

    # Default output derives from the flavor file's own name, not the person's
    # name (which is identical across every flavor) -- using doc.name here
    # once caused every no-"-o" build to silently overwrite the same file.
    out_path = args.output or str(get_project_root() / "data" / "tailored" / f"{flavor_path.stem}.pdf")
    fit_pages = args.fit_pages if args.fit_pages is not None else max_pages
    out = doc.to_pdf(out_path, max_pages=fit_pages, template_id=args.template, typography=typography)

    import pdfplumber
    links = []
    with pdfplumber.open(out) as pdf:
        pages = len(pdf.pages)
        for page in pdf.pages:
            for a in page.annots or []:
                uri = (a.get("data") or {}).get("URI") or a.get("uri")
                if uri:
                    links.append(uri)

    print(f"\nPDF: {out}  ({pages} page{'s' if pages != 1 else ''}, max {max_pages})")
    for u in links:
        print("link:", u)

    if pages > max_pages:
        print(f"\nFAIL: exceeds {max_pages} page(s). Apply the fit tactics in "
              "the create-resume skill's engine-guide.md, then rebuild.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
