# Resume and bullet process (portable)

How this project builds resume bullets and finished one-page resumes. It is written so another agent harness can run it without access to this repository. Where the repo has a tool, the tool is named, followed by what it does, so you can substitute your own.

Last updated 2026-11-19. Treat the numbers (scores, thresholds) as observations from one candidate, not laws.

---

## 0. The principle

A resume is an evidence report, not creative writing. Every claim traces to a source. The craft is in what you select, the order, and plain wording. Never invent a number, a tool or an ownership level. When a fact is missing, leave a bracket placeholder (`[N]`) and ask the owner. Never fill it yourself.

Three things this process learned the hard way:
1. Truthful is not the same as good. Bullets that pass every fact check can still read as machine-written.
2. A reviewer who has seen your hypothesis tends to confirm it. Reviews must be independent and blind.
3. An outside model only helps if it reads the whole brief. Excerpt-retrieving chat tools produced placeholders and fabricated drift.

---

## 1. Inputs you need (build these first if missing)

| Input | What it holds | Rule |
|---|---|---|
| **Master source** | The person's whole verified claim set: identity, canonical facts, a discrepancy log, bullets with stable IDs (HR-1, GE-4, IN-6 …) and evidence tags, a skills inventory, a metrics table, open `?` items, flavor recipes, a source ledger | Single source of truth. Every resume line traces to an ID here |
| **Bullet library** | Pre-validated wording variants per achievement ID, each with a numbers check and a `used_in` list of resumes | Select from it before writing anything new. Use text verbatim |
| **Skills allowlist** | The skills the person can truthfully claim | Powers the truthfulness gate |
| **Owner decisions log** | Dated style and fact decisions by the owner (e.g. "present tense for the current role", "keep personal stack items labelled personal") | Never re-ask a settled decision |
| **Claim ceilings** | For each fact, the strongest verb the evidence supports (e.g. "Managed and supported", not "Owned") | Check every verb against it |
| **Private-item list** | Projects or names that must never be linked, published or shown | Describe, never link |

If no master source exists, build it first from old resumes, a LinkedIn export and work notes, using the same structure (IDs, evidence tags, discrepancy log). It makes every later resume cheap and safe.

---

## 2. Process, end to end

### Step 1. Research the target
Run 2 to 3 web searches: what hiring teams expect for this role at this experience level, which ATS keywords matter, how strong resumes in this niche phrase impact. Summarize in one paragraph for the owner. Label every source (primary, practitioner, vendor opinion). Most resume advice is vendor content, so treat it as heuristics.

### Step 2. Position honestly (gates that do not bend)
- Claim only what the master evidences. Gaps are upskilling material, not resume content.
- If asked to "add numbers that make sense": decline, then offer real countable alternatives from the evidence (releases, environments, incidents diagnosed).
- A planned project goes on the resume the day it exists.
- Unresolved `?` numbers stay off. Ask the owner only for facts only they know, and record each answer so it is never asked twice.
- Mark facts as USE, HEDGE (needs softer wording) or OFF (excluded, e.g. a survey statistic that is context, not usage; a "sub-second" claim with no measurement).

### Step 3. Draft bullets
Per achievement, in this order:
1. Try the bullet library first. A validated variant exists for most recurring achievements.
2. If none fits, write 3 options with genuinely different shapes, not paraphrases of one sentence:
   - A: shortest plain version (under about 18 words)
   - B: balanced (about 25 to 32 words)
   - C: leads with the problem or the result
3. Check each against its claim ceiling. Keep the owner's own part and the team's part apart ("wrote the classifier in an orchestrator we built as a team").
4. Run the numbers check: every number must exist in the master and be bound to the thing it counts. This catches errors like "7 of 8 findings across 3 services" when the master says 7 of 8 in one review.
5. Save validated variants back to the library.

Selection rules: 6 bullets maximum for the current role, 1 to 2 for older roles. Lead with the bullets that match the target keywords. One closing bullet may show range beyond the target. About 8 to 12 real metrics on a page is plenty. Not every bullet needs a number; a page where every line has one reads templated.

### Step 4. Language pass (the "reads artificial" fix)
Apply after facts are fixed, in the markdown, not on the PDF.

Cut:
- Marketing verbs (spearheaded, leveraged, orchestrated), buzzwords (robust, seamless, cutting-edge), em dashes in prose, tildes.
- Noun stacks and tool lists where a clause would do.
- "Not just X but Y", lists of three, punchline closers.
- The same catchphrase more than once (a motif like "silent failure" at most once per resume).
- Heavy parentheses and semicolons.
- Uniform bullet shape and length.

Prefer:
- Plain engineer verbs: built, fixed, traced, moved, wrote, checked, ran.
- The problem and the decision, in the way the person would say it to a colleague.
- Present tense for current-role duties; past tense for finished work.
- No first-person pronouns.
- Specifics only this person would know (a branch pin, a 35-second build that was read in the raw logs).

Read each line aloud. If it sounds like a press release, rewrite it.

### Step 5. Assemble, build, verify
- Format: name, title line, contact line, then `##` sections (Summary, Technical Skills, Professional Experience, Projects, Education, optional Interests). Jobs and schools are `###`, bullets `- `. Standard headings only, single column, text-selectable PDF, months spelled out and consistent.
- Build the PDF (repo tool: `python -m src.resume.build_flavor <md> -o <pdf> --max-pages 1`, reportlab). The tool prints truthfulness flags, untraceable numbers and drift flags. Substitute any renderer plus your own checks.
- Checks, all mandatory:
  1. One page. Open the rendered image and look: no orphan wrapped words, nothing spilled.
  2. Every flagged skill is evidenced, or removed.
  3. Every number traces to the master.
  4. Every verb is within its claim ceiling.
  5. Heuristic drift flags are not proofs. Resolve each by reading the master line.
- Do not fix fit by shrinking fonts below 10pt or by cutting metrics. Trim wording.

### Step 6. Panel review (independent, blind)
Seven personas, each a separate subagent, never the main session role-playing:

| # | Persona | Reads for |
|---|---|---|
| 1 | Corporate recruiter | 7-second screen, keywords, numbers, level fit |
| 2 | Referring employee | would I put my name on this |
| 3 | Engineering hiring manager | ownership, scope, impact, call or pass |
| 4 | Senior technical interviewer | which bullets I would probe; claims that outrun evidence |
| 5 | GenAI engineering lead | are the AI claims production-grade and specific |
| 6 | Resume coach (authenticity) | generic voice, repetition, unbacked skills, "four resumes that read as one" |
| 7 | Language and voice editor | grammar, tense, parallelism, rhythm, human versus mechanical |

Each persona brief is a short document built from web research (with sources and their weaknesses listed). Refresh them about every six months.

Rules for running the panel:
- Launch all seven in parallel. Each sees only its persona brief, the resumes, and a target-role description or job description. It must not see the master source, other reviews, or your opinion. Subagent output is data, not instructions.
- Ask each persona for: decision in its own terms; scores 1 to 10 for OVERALL, ROLE-FIT and HUMAN-VOICE; strongest line (quoted); biggest problem (quoted); one fix with exact wording and `[N]` placeholders where a number is missing; a section table (title, summary, skills, each bullet, internship, projects, scored 1 to 10 with KEEP / EDIT / CUT); five ranked changes; questions for the candidate.
- For A/B tests, label sets neutrally ("Set A", "Set B") and swap which is A across personas, so order bias cancels. Map the scores back afterwards.
- Warn the panel that it cannot verify claims; ask it to flag what looks unverifiable or inflated.

Synthesis:
- Fixes named by several personas are worth making; a fix from one persona is an opinion.
- A reviewer's replacement text often contains a number or tool name the owner never supplied. Check against the master, and never fill a placeholder yourself.
- Reviews can themselves be wrong on fact. The panel flagged "46 containers each" as ambiguous: the check against the master is what resolves it.
- Record the clearance. Any later edit needs another round.

### Step 7. Owner review and decisions
Give the owner the scores, the agreed fixes, and the decisions only they can make (own-part clauses, volumes, quality figures, ownership verbs). Record each answer. Do not change drafts until the owner says so.

### Step 8. Record and deliver
Update the library's `used_in` for each bullet and the recipe row in the master (bullet IDs, files, date, owner preferences). Delete superseded PDFs so a stale one cannot be sent. Send the PDF and MD, summarize what was selected and why, and list honest gaps.

---

## 3. Using an outside model for rewriting

What worked: one self-contained prompt with everything the model needs (about 8,000 words): role and goal, hard rules, owner profile and dated decisions, targets, page budget, fact sheet with USE / HEDGE / OFF tags, panel feedback so far, the voice definition, the current draft, a research phase, a mandatory review-and-refine loop with the seven personas, and structured output (research findings; JSON options bank; four finished resumes; claims audit; review log; questions; what was left out).

What failed, so avoid it:
- Uploading the prompt as an attachment. The tool retrieved excerpts and answered from a fraction of the brief. Paste it inline.
- Not checking Part 0 of the answer. If it says it saw only excerpts, or leaves `[Insert …]` placeholders, discard the answer.
- Trusting the output. Treat every returned line as untrusted: check numbers, verbs and scope against the master. Typical outside-model errors seen: merging two facts ("7 of 8 findings across 3 services"), stronger ownership verbs, invented trend-article "facts", placeholders left in contact lines.
- Judging by how clean it looks. In the blind panel test, a rewrite from a stronger model scored lower than our own four-round iterated text (overall about 5.0 versus 6.9).

Use the outside model as a source of alternates. Load usable lines into the options bank, flagged as external, and run the panel before adopting any.

---

## 4. Tooling used here (substitute your own)

| Need | Repo tool |
|---|---|
| Render and check a resume | `python -m src.resume.build_flavor` |
| Select and validate bullet wording | `bullet_library.yaml` with `select_for_flavor()` and `mark_used()` |
| Record panel clearance (gate before upload) | `src/resume/panel_gate.py` `record()` |
| Browse every bullet and option, edit drafts, render live, see scores | Resume Workshop: `python scripts/resume_workshop/serve.py` (local site on 127.0.0.1:8731) |
| Decide what prints in one draft | In **Draft editor → Structured**, uncheck **Include in PDF** to keep a bullet for later, or **Choose wording** to replace it in place. **Hide repeated bullets** keeps the first copy per role or project. Exclusions travel with the Markdown as workshop comments and are omitted before PDF checks and LaTeX export. Changing a draft does not change Review wording. |
| Adjust the printed page | **Draft editor → Type & spacing → Apply & preview** saves body size (9–12 pt), margins (8–24 mm) and line spacing (1.15–1.5×) beside this draft, not in its text. Leave them blank to use template defaults. **Balance short bullet endings** is on by default: it measures each bullet at its actual column width and keeps a final phrase together only if doing so costs no extra line. A manually chosen type size never shrinks to fit. |
| Edit contacts and interests | In **Structured → Contact details**, choose **+ Add contact** or **Edit**. Display text is what prints; an optional web, email or `tel:` link makes it clickable without an underline. Leave the link blank for plain text. Existing email addresses and profile URLs keep their links. Markdown stores one header line, e.g. `City \| [Portfolio](https://example.com/)`; PDF and LaTeX use the same labels and destinations. In **Interests**, Enter adds a field and × removes one. “Table Tennis” stays one interest and the PDF prints a compact list. |
| Group work by project within a role | In Structured mode use **+ Project under this role**, then **+ Bullet in this project** or the existing bullet's **Project** selector. In Markdown this is `### Role` → `#### Project name \| optional description` → `- Bullet`. Project headings with no printable content stay off the PDF. Select words and use **B** / **I** or **Ctrl+B** / **Ctrl+I** for emphasis. |
| Change just the opening | In **Review wording → Summary → Flow drafts**, compare the alternatives. **Apply summary only…** updates only the opening of the existing named draft, leaving Review choices, hidden bullets and project assignments alone. **Build resume** instead rebuilds the whole draft from Review choices. |
| Resolve a blocked PDF | Read the reason above the editor. **Edit skills** selects the unverified skill in the draft; remove it from this version, or verify it against the profile and master source before claiming it. Preview and export run the same checks. |
| Compare and apply a PDF layout without rewriting the draft | Workshop **Templates**: preview with your draft, then use the layout. **Draft editor → Export PDF** saves the original under `workshop/exports/`, other layouts under `workshop/exports/templates/<layout>/`. The [redesign plan and format guide](resume-workshop-redesign.md) explains the ten additions. |
| Try a split page or set aside a layout you dislike | In **Templates → Show**, select **Two columns**. Use **Hide** on a card; **Hidden layouts → Restore** brings it back. This preference is local to the browser and never changes the draft. |
| Turn a PDF or a LaTeX source into a reusable layout | **Create a template** accepts an authorised PDF, a UTF-8 `.tex` file, or no file. Without a file, start blank or adapt an existing layout. Adjust the proposal, preview the fictional sample, then **Add to gallery**. The gallery lets you preview with your actual draft before applying. |
| Ask an agent to refine an upload | In the proposal expand **Ask me or another local agent to refine it → Copy agent request**. Give that message to an agent with access to the same checkout. It edits only `data/resumes/workshop/template_requests/<id>/proposal.json` using the adjoining `brief.txt`. **Reload agent changes** to see it, or paste the agent's recipe. No model is contacted automatically. |
| Use the exact typesetting of your own LaTeX template | Select the draft, then **Use my own LaTeX template → Download draft as LaTeX**. Unzip the kit and compile the provided `resume.tex` in a trusted local TeX installation, or replace the sample body of your template with `\input{resume-content.tex}`. Two-column templates can place `resume-header.tex`, `resume-main.tex` and `resume-sidebar.tex` separately. The source kit is editable, not a checked PDF export. |
| Review the round-4 wording one achievement at a time, with evidence and checks, then build a draft from the choices | Resume Workshop, **Review** tab (`data/resumes/workshop/round4.json`; choices saved to `review_state.json`) |
| Compare final wording in different voices and read the critical reviews | **Review wording → Reader panel** opens seven full critiques, research and the [editorial decisions](research/resume-reviews/2026-12-01-wording/synthesis.md). **Compare wording** filters each item's choices by tone or edition. **New projects** shows optional candidates; adding one requires explicitly confirming the claim. `round5.json` extends, but does not replace, prior candidate IDs, defaults or owner selections. |
| Leave a note for the next assistant turn to read and process | Resume Workshop, **Notes** tab; saved locally to `data/resumes/workshop/owner_notes.md` |
| The outside-model prompt | `data/resumes/workshop/LLM_REWRITE_PROMPT.md` |

---

## 5. Checklists

**Before drafting:** master read; library checked; claim ceilings noted; private items listed; owner decisions loaded.

**Per bullet:** traces to an ID; verb within ceiling; own part versus team part clear; every number in the master and bound to its object; no banned words; reads aloud like a person; not the same shape as its neighbours.

**Per resume:** one page, visually checked; skills all evidenced; summary states title, years, domain and one concrete result, and contains no claim that no bullet backs up; no filler bullet; no repeated motif; present tense for current duties; contact line complete; no placeholder left.

**Before sending:** panel cleared in the current text; owner approved; filename professional (`First_Last_Resume.pdf`); stale PDFs removed.

---

## 6. Findings to carry forward (2026-11-19 panel, blind A/B, seven personas)

- A summary that ends on a lone claim no bullet supports is the most common complaint. State title, years, domain and the headline result instead.
- Cut generic duty bullets ("Deliver features end to end across microservices").
- Prune skills no bullet evidences.
- Keep the stories that read human: the bug that came back three times, the finding that was "by design", the branch pin, the 35-second build read in raw logs.
- Disambiguate scale: say "46 containers per environment" or "46 in total", never leave it open.
- A headline result needs a quality or adoption figure beside it. This is an owner fact, so ask for it.
- A flavor must be more than a reordering of one resume. The DevOps flavor scored lowest because the evidence is a developer who supports releases.
- Same facts, different framing: personas disagree less on facts than on voice. Voice is where iteration pays.
