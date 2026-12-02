# Resume Workshop

A local site and command-line engine for writing resumes by hand, checking every claim against a verified master source, and
rendering the real PDF. Everything runs on your machine; the server listens on localhost only and nothing is sent anywhere.

## Quick start

```
git clone <this repository>
cd resume-workshop
pip install -r requirements.txt
python scripts/resume_workshop/serve.py          # then open http://localhost:8731
```

The first run creates a `workspace/` folder filled with **fictional demo data** (a person called Ada Example), so every screen has
something to show. To use it for yourself, replace the contents of `workspace/` with your own data (see below) and delete
`workspace/.demo-data`.

## Your data stays out of the code

This repository is code plus demo data. Your own data lives only in `workspace/`, which `.gitignore` excludes, so it can never be
committed by accident. A second lock, `scripts/check_no_personal_data.py`, checks everything git would publish (file types, your
name, email, phone, employer, secrets, commit author emails) and refuses if anything personal is found.

```
python scripts/check_no_personal_data.py --install-hook     once, after cloning: runs the check before every commit and push
```

Put extra words the guard should watch for (friends' names, a previous employer) in `workspace/.private-terms.txt`, one per line.

## The workspace

```
workspace/
  config/profile.yaml          name, years of experience, verified skills (the truthfulness gate reads these)
  data/resumes/
    MASTER_SOURCE.md           the single source of truth: every claim and number a resume may use
    flavors/                   one resume per target role, named <First>_<Last>_<Role>.md
    workshop/                  wording bank, your choices, answers, notes, drafts, exports
    bullet_library.yaml, panel_reviews.yaml, categories/   optional
  data/tailored/               built PDFs
  docs/research/               review notes the workshop can show
```

`examples/home/` is the complete demo of this shape. To keep your data somewhere else, set `RESUME_HOME` to that folder.

## Commands

```
python scripts/resume_workshop/serve.py [port]                          the site (default port 8731)
python -m src.resume.build_flavor workspace/data/resumes/flavors/<Flavor>.md     build and check one PDF
python -m pytest                                                        tests (they run on the demo data only)
```

## Layout

| Path | What it is |
|---|---|
| `src/resume/` | The engine: parser, truthfulness and drift checks, bullet library, PDF layouts, panel gate |
| `src/config_loader.py` | The one place that knows where the workspace is and reads the profile |
| `scripts/resume_workshop/` | The local site: `serve.py` and its `static/` pages |
| `scripts/check_no_personal_data.py` | The leak guard |
| `examples/home/` | The fictional demo workspace, copied to `workspace/` on first run |
| `tests/` | Tests, run against a throwaway copy of the demo data |
| `docs/` | Process and design guides |

## Rules

- No real name, contact detail, employer or claim in this repository. Test fixtures and demos use the fictional Ada Example.
- The site shows files only from the workspace (never a folder named `private`) and writes only under `data/resumes/workshop/`.
- A resume may only say what `MASTER_SOURCE.md` supports; the build refuses employer, title or date drift and unverified skills.
- Checks against your own real data are opt-in: set `RESUME_REAL_HOME` (see `tests/test_workshop_studio.py`).

## Licence

MIT, see `LICENSE`.
