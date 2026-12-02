# Resume Workshop: redesign and delivery plan

For the person who writes, reviews and exports a resume, and for the next person maintaining the local workshop.

**Start with one draft, not with six tools.** Pick up the last draft, decide what belongs on the page, choose what the reader should see first, and inspect the actual PDF. Evidence, questions and notes should be one step away without interrupting that sequence. A format changes presentation, not facts. This is a private editing tool, not a landing page or an application-submission service.

## What the existing workshop gets right, and where it breaks down

The starting point is the six-view version on `claude-workspace`. Keep the round-four evidence, owner-only decisions, keyboard review, Markdown editing, history, searchable source files and the real PDF engine. Do not start a parallel bank, replace the CRM, rewrite bullets, or migrate someone's working documents to a new database.

| Before (observed) | After (design) | Why / acceptance |
|---|---|---|
| An isolated Chromium session at 390 x 844 reported a 653px document on **all six** screens. The header, library split and score tables have fixed minimum widths. | One workspace navigation, a compact menu on small screens, and panels that stack or switch intentionally. | At 320, 390, 768 and desktop widths the document must not scroll sideways. A wide data table may scroll *inside its own region*. |
| `static/app.js:init` loads every view and `openDraft` renders a PDF even when opening Notes. Returning depends on browser storage rather than an address. | Give screens stable addresses and a common draft context. Open Notes without starting a PDF build; render when entering the editor or explicitly requesting a preview. | A saved link, refresh and Back return to the intended screen. Skip link, visible focus, meaningful headings and reduced motion work throughout. |
| `static/review.js:candCard` repeats word counts; a candidate's `.top` also matches the sticky app header. On phones the entire queue and build controls precede the decision. | Put the wording first, keep supporting evidence expandable, collapse the phone queue and move build controls below the decision. | Reach a candidate, inspect its source, choose or skip, then build without losing the selection. |
| `static/app.js:doRender` turns any request made during rendering into a later **preview**, including an explicit export. | Treat an export as a separate user action. Tie the response to the draft, text and format that requested it. | An export clicked during a preview still produces the intended file; an old result cannot label a newer layout. |
| `serve.py` mixes HTTP, file writes, research aggregation, composition, subprocesses and PDF inspection. Draft writes have no stale-version check. | Separate draft storage and rendering from HTTP. Keep the existing composition and validation rules; consolidate writes and return useful errors. | Two open editors must not silently overwrite each other's draft text. Legacy drafts and exports must open without conversion. |

## Screen-by-screen design

| Destination | Main action | Supporting sections and states |
|---|---|---|
| **Overview** | Continue the active draft | Show the current draft and layout; show actual review progress and outstanding questions; offer a direct route to wording, templates or notes. No invented quality score. |
| **Review wording** | Choose wording for one achievement | Queue by section; outstanding and owner-only filters; recommendation versus explicit choice; edit, skip, source evidence, owner questions and composition controls. Choosing a recommendation is not owner approval of another item. |
| **Draft editor** | Edit and preview one draft | Draft selector and separate management actions; structured editor or Markdown; bank of bullets, summaries, skills, other lines and master facts; PDF pane with page count, warnings and separate export action. Empty, saving, conflict, failed-render and exported states are different. |
| **Templates** | Apply a layout to this draft | Show the original plus ten alternatives. Show a real sample page, who it suits, the leading section and the source of the convention. Search by use case; show which is in use. Applying a layout must not change a byte of the Markdown. |
| **Source library** | Find and read the evidence | Search by title, group or path; distinguish no selection from no matches; jump to a heading and copy text. On a narrow screen, the file list must not squeeze the reader into a sliver. |
| **Panel feedback** | Locate a useful reviewer finding | Put the qualitative findings before historical score tables. Group the tables by review round; preserve the score scale, context and link back to source reviews. Scores belong to the reviewed text, not the current PDF template. |
| **Owner questions** | Supply a missing fact | Open versus answered filter; explain why the fact matters and which wording it strengthens. Saving an answer does not insert it into a resume. Load failures must not be mistaken for an empty answer sheet. |
| **Private notes** | Leave a note for the next conversation | One writing surface, local save status, explicit save and character count. Never fabricate a continuation of an incomplete note. Saving is not sending a message. |

**Visual and interaction system:** use paper-like reading surfaces, an ink-coloured navigation rail, one accent for actions, and separate colours *plus text* for decision states. Keep dense editor controls close to their text; use larger type and more space where people read alternatives. Respect the saved light/dark choice. Use a split view only when both sides remain readable. Navigation and keyboard review need no entrance animation. No decorative images, online fonts, tracking, UI framework or cloud preview service.

### Design tools considered

Inventory: the workspace `.claude/skills` contains 21 entries, including six manual/local helpers not exposed as callable skills in this session. They need not all run.

| Group | Skills considered | Decision here |
|---|---|---|
| Direction and feedback | `design-router`, `emil-design-eng`, `design-taste-frontend`, `mobile-native`, `break-ui` | Route as a working app. Use interaction and mobile guidance and test awkward widths/data. Borrow visual hierarchy, not the marketing-site hero, scroll effects or forced screen heights. |
| Motion and input | `animate`, `choreograph`, `gestures`, `apple-design`, `animation-performance`, `motion-audit`, `animation-vocabulary` | Keep normal browser navigation, typing and scrolling. No drag-only control, elaborate scene or transition between routine decisions. |
| Other tools | `brandkit`, `ask-sonner`, `grill-me` | No identity deck, React toast library or interview is necessary to choose a resume layout. |
| Manual helpers and directions | `prototype`, `pick-ui-library`, `learn-taste`, `minimalist-ui`, `high-end-visual-design`, `industrial-brutalist-ui` | Comparing actual PDFs is more useful than a style switcher. Keep the current native controls. Do not combine three competing visual systems. |

## Ten additions, not ten recolours

These are original workshop designs based on established resume *families*. There is no reliable top-ten popularity ranking in the cited material. The recommendation is about which evidence a reader needs first, not an endorsement, an official university template or a guarantee about applicant tracking systems (ATS).

| New format | Best reason to choose it | Evidence prioritized when present | Basis |
|---|---|---|---|
| Classic Chronological | Moving to a similar role with a clear employment history | Dated experience | CareerOneStop |
| Professional Profile | A short introduction makes a varied career easier to read | Summary, then work | Yale |
| Technical Skills | The hiring team first needs to see relevant tools and where they were used | Skills, then projects; dated work retained | Yale |
| Project Portfolio | Shipped projects are better evidence than job titles | Projects | MIT |
| Graduate | A degree or recent project is the strongest qualification | Education | Harvard, MIT |
| Research to Industry | Methods, studies or applied research establish relevance | Research or publications | MIT |
| Leadership Brief | Scope and responsibility matter more than a tool inventory | Leadership and achievements | Harvard, Yale |
| Consulting Engagements | Selected engagements show the work a client can buy | Engagements or selected projects | Harvard's section-priority guidance; workshop adaptation |
| Career Change Hybrid | Transferable skills need context without hiding dates | Skills, then work experience | CareerOneStop |
| Community & Service | Service or community leadership is directly relevant | Service and volunteering | Yale |

The existing **Original** format remains the default. Keep an unrecognised section and its entries; never drop it because a template does not name it. Missing sections are not prompts to invent content. Avoid photographs, skill meters and a purely functional format that removes dated history. None of the source documents or their sample text is redistributed.

Sources checked 1 December 2026:

- [Harvard Mignone Center: Creating a Strong Resume](https://careerservices.fas.harvard.edu/resources/create-a-strong-resume/) -- bullet-point and paragraph approaches, consistent emphasis, headings ordered for relevance and entries ordered within sections.
- [MIT CAPD: Sample resumes](https://capd.mit.edu/resources/sample-resumes/) -- examples for students, engineers, projects, advanced degrees and researchers.
- [Yale Office of Career Strategy: Resume templates](https://ocs.yale.edu/resources/ocs-resume-template/) -- distinct summary, technical, common-good and alumni examples.
- [CareerOneStop: Resume formatting](https://www.careeronestop.org/JobSearch/Resumes/ResumeGuide/formatting.aspx) -- chronological, functional and combination formats, including why a complete employment history matters. The guidance was available in the indexed result; a direct fetch returned HTTP 403.

## Backend design and rollout

1. **Catalog and renderer.** One allowlisted catalog supplies both the CLI and the web gallery. The PDF engine orders whole sections for presentation and applies type, spacing and heading treatments. Actual draft previews and exports use the same validated build; gallery thumbnails use fictional sample data. The format is never inserted into resume prose.
2. **Draft storage.** Markdown remains canonical. A small adjacent metadata file stores a chosen layout; absent metadata means Original. Validate names and format IDs before writing; write atomically (publish a complete new file rather than half an update). Compare a content revision on save and return a conflict rather than silently losing text. Notes, decisions and answers use the same principle: the browser returns the version it read, and a stale save gets HTTP 409 instead of replacing newer work. Older clients without version information retain their original contract. Keep previous Markdown snapshots and move withdrawn drafts to local trash. Do not import data into the CRM.
3. **Render lifecycle.** Keep temporary draft text and previews private to the server process, with bounded parallel builds, a timeout and expiry. Preserve the existing truthfulness, metric and page checks. A preview is temporary; an export has a durable, format-specific location. Old unqualified PDF links still address the original layout. A blocked PDF is not reported as a successful export.
4. **Navigation and screen work.** Start with the editor-to-template-to-export loop. Add Overview and addressable navigation; then fix Review, Library, Scores, Questions and Notes against the same shell. Preserve existing file paths, choices and keyboard shortcuts. No network request is needed to use a shipped format; source links are optional reading.
5. **Acceptance and rollback.** Verify one existing draft with no metadata, each new template, a custom section, an in-flight preview followed by export, two editors with stale revisions, a blocked render, notes and answers recovery, and a narrow-screen navigation pass. Keep interactive testing away from the owner's actual drafts and notes. Rollback needs no migration: the legacy tool still reads the Markdown and the original PDF; optional layout metadata and separate layout exports can remain untouched.

Use the Software Factory's distinction between observed results and owner acceptance, not its full multi-agent release process. The hands-on decision is simple: open one familiar draft in Original and Classic Chronological, then try Project Portfolio. If the owner cannot explain which evidence moves up, the gallery has not done its job. A successful local PDF and selectable text do not prove compatibility with a particular employer's ATS; real phone and owner acceptance are separate checks.

### Local delivery record

| Check | Evidence |
|---|---|
| Before | `python -m pytest -q tests\test_resume_workshop.py tests\test_resume.py` returned **41 passed, 1 failed**: Windows refused an immediate second replacement of the note file. Atomic writes now retry transient Windows sharing failures without deleting the prior file. |
| Focused suite | From the repository root: `python -B -m pytest -q tests\test_resume.py tests\test_resume_templates.py tests\test_resume_workshop.py tests\test_workshop_drafts.py tests\test_workshop_studio.py --tb=short` returned **57 passed**. The browser test holds a preview request open while exporting and works only on disposable drafts, notes, decisions and answers. |
| Actual workshop | The local catalog served **11** layouts (10 additions and Original). A read-only Chromium pass using real workshop data found no document overflow on any of the eight screens at 320, 390, 768 or 1440px. The test suite also checks 1024px. |
| Format choice today | With no wording edits, **general** renders in one page in Classic Chronological. **round4** renders in one page in Original and two pages in each of the ten new layouts. No page was cut off or content removed to make a one-page promise. |
| Not assessed | Physical-phone interaction, an employer's ATS and the owner's preference for a particular layout. No external service received a draft. |

## Extension: two columns and private template references

The original eleven layouts remain available; the gallery now also has three two-column formats. **Margin Notes** keeps experience in the main column and puts supporting details on the right. **Studio Rail** leads with projects and puts supporting details on the left. **Research Spread** gives research and publications a wider right column. Both columns continue across pages; a layout never removes content to meet a page limit. **Hide** is reversible and does not change the layout applied to a draft. A single column remains a safer choice for applicant systems that read across the page instead of down each column.

**Create a template** proposes a layout from a blank page, a permitted PDF (up to 4 MiB), or a UTF-8 LaTeX reference (up to 256 KiB). PDF analysis estimates a column gap, font family, alignment, rules and accent from the first page. Image-only pages start with manual settings; encrypted or unreadable files are refused. LaTeX import recognises literal declarations (for example `\columnratio`, paired `minipage` widths and a dark HTML accent). It never executes a class, package, include or shell command. Neither importer transcribes resume text. The result is a starting point, not a pixel-perfect conversion.

The **proposal** is a versioned JSON recipe: names of supported fonts, heading treatments, colours and section placements. An agent may refine this file using the private brief. The owner's separate **Add to gallery** action publishes the recipe; it does not apply the layout. Publishing or discarding removes the workshop's copied reference, not the original. Pending files and published custom recipes are ignored by Git. The workshop contacts no external AI or conversion service.

For exact LaTeX typesetting, use **Download draft as LaTeX** instead of the style importer. The archive contains an original `resume.tex` starter plus escaped content files for a full resume or individual columns. Compile your own trusted template locally with those inputs. The workshop PDF still comes from its normal validated build; it does not pretend to be a TeX-compiled preview.

Local checks (1 December 2026): `python -B -m pytest -q tests\test_resume.py tests\test_resume_templates.py tests\test_template_references.py tests\test_resume_workshop.py tests\test_workshop_drafts.py tests\test_workshop_studio.py --tb=short` returned **67 passed**. The browser journey used a disposable draft and reference. With the actual unchanged `general` and `round4` drafts, the checked PDF preview was **one page** for Margin Notes and Studio Rail and **two pages** for Research Spread. The source archive was inspected; no TeX installation was available for a compilation check.
