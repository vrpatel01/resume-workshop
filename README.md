<div align="center">

# Resume Workshop

**Write your resume by hand, with every claim checked against your own facts.**

A private, local site for drafting resumes you can stand behind. Nothing is uploaded, nothing is rewritten for you,
and a bullet that says more than your facts support gets flagged before it reaches a PDF.

<img src="docs/screenshots/tour.gif" alt="A slideshow of the seven screens: overview, review wording, draft editor, templates, source library, owner questions and a phone view" width="900">

</div>

## Why this exists

Most resume tools write for you. This one helps you write it yourself, honestly:

- **One source of truth.** You keep a single `MASTER_SOURCE.md` with every job, project and number you can back up.
- **Claims are checked.** The build flags numbers that are not in your source, skills that are not in your verified list, and
  employer, title or date wording that drifted from the record.
- **You choose the words.** Compare several wordings of each achievement side by side, pick one or write your own.
- **The preview is the real PDF**, built by the same engine that makes your final file. What you see is what you send.
- **Private by design.** It runs on your computer and listens on `localhost` only. Your data stays in one folder that git ignores.

## A quick tour

Seven screens, one at a time. Every image uses the built-in fictional demo person, "Ada Example".

**1. Overview.** Pick up where you left off: your draft, what is decided, what is still open.

<p align="center"><img src="docs/screenshots/01-overview.png" alt="The overview screen" width="900"></p>

**2. Review wording.** One achievement at a time, with the evidence behind it. Keys: `1`-`9` choose a wording, `E` edits, `S` skips, `N` jumps to the next undecided item.

<p align="center"><img src="docs/screenshots/02-review-wording.png" alt="The review wording screen" width="900"></p>

**3. Draft editor.** Edit on the left; the right side is the real PDF, rebuilt with every check.

<p align="center"><img src="docs/screenshots/03-draft-editor.png" alt="The draft editor with the rendered PDF beside it" width="900"></p>

**4. Templates.** Compare 14 layouts on the same sample, then apply one without changing a word.

<p align="center"><img src="docs/screenshots/04-templates.png" alt="The templates screen" width="900"></p>

**5. Source library.** Your master source, drafts and past resumes in one place.

<p align="center"><img src="docs/screenshots/05-source-library.png" alt="The source library screen" width="900"></p>

**6. Owner questions.** The facts only you know, asked once, with the reason each one matters.

<p align="center"><img src="docs/screenshots/06-owner-questions.png" alt="The owner questions screen" width="900"></p>

**7. On a phone.** The layout adapts to small screens.

<p align="center"><img src="docs/screenshots/07-on-a-phone.png" alt="The review screen on a phone" width="280"></p>

## Quick start

You need **Python 3.10 or newer** (developed and tested with 3.12 on Windows) and **git**.

```bash
git clone https://github.com/vrpatel01/resume-workshop.git
cd resume-workshop
pip install -r requirements.txt
python scripts/resume_workshop/serve.py
```

Open **http://localhost:8731**. The first run creates a `workspace/` folder filled with fictional demo data, so every screen has
something to show. Click around, edit the demo draft, export a PDF.

## Use it for your own resume

Your data lives in the `workspace/` folder, the only place the app keeps or changes your files.

1. **Replace the demo.** Delete `workspace/.demo-data`, then put your own files in `workspace/` using the same shape as the demo
   (see [The workspace](#the-workspace)). Easiest start: edit `workspace/config/profile.yaml` and `workspace/data/resumes/MASTER_SOURCE.md`.
2. **Write your master source.** List each job as `### 4.1 Employer — Title | City | Mon YYYY – Present`, with the facts and numbers
   you can back up. Every number on a resume must appear here.
3. **List your verified skills** in `workspace/config/profile.yaml`. The build refuses skills that are not on the list.
4. **Draft in the Draft editor**, compare wordings in Review wording, preview the PDF, and export.

### The workspace

```
workspace/
  config/profile.yaml          your name, years of experience, verified skills
  data/resumes/
    MASTER_SOURCE.md           the single source of truth
    flavors/                   one resume per target role, named <First>_<Last>_<Role>.md
    workshop/                  your drafts, wording bank, answers and notes
  data/tailored/               built PDFs
  docs/research/               review notes the site can show
```

[`examples/home/`](examples/home) is the complete demo of this shape. To keep your data elsewhere, set the `RESUME_HOME`
environment variable to that folder.

## Your data stays private

This repository holds **code and fictional demo data only**.

- `workspace/` is in `.gitignore`, so your resumes, contact details and notes cannot be committed by accident.
- A second lock, [`scripts/check_no_personal_data.py`](scripts/check_no_personal_data.py), checks everything git would publish:
  your name, email, phone, employer, school, links, secret-looking tokens, and the author email on each commit. It prints where
  the problem is, never the value. If you plan to contribute or fork, run this once:

  ```bash
  python scripts/check_no_personal_data.py --install-hook
  ```

  Put extra words it should watch for (a friend's name, a former employer) in `workspace/.private-terms.txt`, one per line.
- The server binds to `127.0.0.1`, shows only files from your workspace, and writes only under `workspace/data/resumes/workshop/`.

## Command line

```bash
python scripts/resume_workshop/serve.py [port]        # the site (default port 8731)
python -m src.resume.build_flavor workspace/data/resumes/flavors/<Flavor>.md   # build and check one PDF
python -m pytest                                       # tests (they use the demo data only)
python scripts/make_screenshots.py                     # retake the README screenshots from the demo data
python scripts/make_slideshow.py                      # rebuild the animated tour (docs/screenshots/tour.gif) from them
```

## Good to know

- **PDF font.** The PDF uses Lato when it is installed on your system and falls back to a standard font otherwise. For identical
  output everywhere, install Lato.
- **Platforms.** Developed and tested on Windows. It is plain Python and should run on macOS and Linux, but that is untested.
- **Browser tests.** A few tests drive a real browser; they run only if you `pip install playwright && playwright install chromium`
  and are skipped otherwise.

## Project layout

| Path | What it is |
|---|---|
| `src/resume/` | The engine: parser, truthfulness and drift checks, bullet library, PDF layouts, panel gate |
| `src/config_loader.py` | The one place that knows where the workspace is and reads your profile |
| `scripts/resume_workshop/` | The local site: `serve.py` and its `static/` pages |
| `scripts/check_no_personal_data.py` | The leak guard |
| `examples/home/` | The fictional demo workspace, copied to `workspace/` on first run |
| `tests/` | Tests, run against a throwaway copy of the demo data |
| `docs/` | Process and design guides, and the README screenshots and animated tour |

## Contributing

Issues and pull requests are welcome. Please keep real names, contact details and employers out of code, tests and docs: use the
fictional Ada Example. Run `python -m pytest` and `python scripts/check_no_personal_data.py` before you push.

## Licence

[MIT](LICENSE)
