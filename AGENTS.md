# Resume Workshop

A local site and command-line engine for writing resumes by hand and checking every claim against a verified master source.
This file is the tool-agnostic source for AI agents; `CLAUDE.md` only points here.

## Status

Working: the engine (`src/resume/`), the local site (`scripts/resume_workshop/`), the demo workspace and the leak guard.

## The rule that matters most: this repository is public

- It holds **code and fictional demo data only**. Real data lives in `workspace/`, which `.gitignore` excludes.
- Never put a real name, email, phone number, employer, link or claim in a tracked file, a test, a doc or a commit message.
  Tests and examples use the fictional Ada Example (Example Corp, example.org).
- Before any commit or push run `python scripts/check_no_personal_data.py` (`--install-hook` makes git run it for you).
  If it reports something, fix the file or move it into `workspace/`; never weaken the guard to get past it.
- Commits use a no-reply author email, never a work or personal address (the guard checks this).

## Architecture

- `src/config_loader.py`: the one place that finds the workspace (`RESUME_HOME`, else `workspace/`, created from
  `examples/home/` on first run) and reads the profile. Nothing else hard-codes a path to data or a person.
- `src/resume/`: parsing, truthfulness and drift checks against `MASTER_SOURCE.md`, PDF layouts (reportlab), panel gate.
- `src/resume/cli.py`: JSON commands (`python -m src.resume.cli ...`) for programs that cannot import this package because they have their own `src`
  (a calling project runs them with `RESUME_HOME` set to its own data folder).
- `scripts/resume_workshop/`: a stdlib HTTP server and a plain JS front end. Binds to 127.0.0.1; writes only under
  `data/resumes/workshop/`; reads only from the workspace and the guides in `docs/`.

## Conventions

- Run `python -m pytest` before a push. Tests use a throwaway copy of `examples/home/`; checks against real data are opt-in
  through `RESUME_REAL_HOME`.
- A resume may only say what `MASTER_SOURCE.md` supports. Never add a skill, employer or number the source does not have.
- UI: never ship the browser's default scrollbar; hide page-chrome scrollbars and give any scrolling region a slim themed thumb.
- Keep names of people and employers out of code and labels; they come from the workspace data.
