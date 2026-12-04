"""A small command line over the engine, for programs that cannot import it.

Another project that has its own top-level `src` package cannot import this one (both are called `src`). It runs these commands
instead, with RESUME_HOME set to the folder that holds its data, and reads one JSON document from standard output.

    python -m src.resume.cli panel-status <flavor>                 -> {"state": "ok|changed|never", "why": "..."}
    python -m src.resume.cli panel-record <review-id> <flavor>... [--summary TEXT]
    python -m src.resume.cli flavor-path <flavor>                  -> {"path": "..."}
    python -m src.resume.cli stale-variants                        -> {"stale": ["variant-id", ...]}
    python -m src.resume.cli drift-flavors                         -> {"checked": n, "identity": {name: [flag, ...]}, "temporal": {...}, "master_companies": [...]}
    python -m src.resume.cli outbound-check                        (stdin: {"texts": ["...", ...]})
                                                                   -> {"flags": [{"kind", "text", "detail", "blocking"}, ...]}
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from src.config_loader import get_project_root
from src.resume import bullet_library, drift, panel_gate
from src.resume.updater import ResumeDocument


def _out(payload: dict) -> int:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.resume.cli", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("panel-status")
    s.add_argument("flavor")
    r = sub.add_parser("panel-record")
    r.add_argument("review_id")
    r.add_argument("flavors", nargs="+")
    r.add_argument("--summary", default="persona panel, changes applied")
    p = sub.add_parser("flavor-path")
    p.add_argument("flavor")
    sub.add_parser("stale-variants")
    sub.add_parser("outbound-check")
    sub.add_parser("drift-flavors")
    args = ap.parse_args(argv)

    if args.cmd == "panel-status":
        state, why = panel_gate.status(args.flavor)
        return _out({"state": state, "why": why})
    if args.cmd == "panel-record":
        panel_gate.record(args.review_id, args.flavors, summary=args.summary)
        return _out({"recorded": args.flavors})
    if args.cmd == "flavor-path":
        return _out({"path": str(panel_gate.flavor_path(args.flavor))})
    if args.cmd == "stale-variants":
        return _out({"stale": bullet_library.check_staleness(bullet_library.load_library())})
    if args.cmd == "drift-flavors":
        home = get_project_root() / "data" / "resumes"
        master = (home / "MASTER_SOURCE.md").read_text(encoding="utf-8")
        identity, temporal = {}, {}
        paths = sorted((home / "flavors").glob(f"{panel_gate.load_profile().file_prefix}*.md"))
        for path in paths:
            doc = ResumeDocument.parse(path.read_text(encoding="utf-8"))
            identity[path.name] = [str(f) for f in drift.check_identity(doc, master)]
            temporal[path.name] = [str(f) for f in drift.check_temporal(doc)]
        return _out({"checked": len(paths), "identity": identity, "temporal": temporal,
                     "master_companies": sorted({j["company"] for j in drift._master_jobs(master)})})
    if args.cmd == "outbound-check":
        texts = json.loads(sys.stdin.read() or "{}").get("texts", [])
        master = (get_project_root() / "data" / "resumes" / "MASTER_SOURCE.md").read_text(encoding="utf-8")
        library = drift.library_texts()
        today = date.today()
        flags = [f for t in texts if t for f in drift.check_outbound(t, master, library, today)]
        return _out({"flags": [{"kind": f.kind, "text": f.text, "detail": f.detail, "blocking": f.blocking} for f in flags]})
    return 2


if __name__ == "__main__":
    sys.exit(main())
