# Resume bullet craft for a ~3-year software engineer (reusable across JDs, self-standing, credible metric)

Researched: 2026-11-19


Method: capability-first generic queries (no names, employers or projects). Four angles: formula frameworks, reader behaviour, metrics and honesty, engineering specifics. Several primary pages blocked fetch (LinkedIn returned 403, one PDF unreadable); where so, the claim rests on secondary coverage and is flagged. Most engineering-specific sources are vendor or blog content; treat them as practice, not evidence.

---

## 1. Frameworks compared

| Framework | Shape | What the primary source says | Helps | Hurts | Sources |
|---|---|---|---|---|---|
| Google X-Y-Z | "Accomplished [X] as measured by [Y], by doing [Z]" | Laszlo Bock's 2014 LinkedIn post: active verb, numeric result, baseline for comparison, then the actions. Primary page blocked (403); wording is from secondary quotes. | Forces a result, a measure and a method in one line. Z gives the interviewer something to probe. | Mechanical use ("copy and swap variables") reads templated. Needs a measurable Y, which is not always available. Bock himself says resumes are weak predictors; the formula is presentation advice, not validity evidence. | [Bock post (primary, not fetched)](https://www.linkedin.com/pulse/20140929001534-24454816-my-personal-formula-for-a-better-resume/), [Inc coverage](https://www.inc.com/bill-murphy-jr/google-recruiters-say-these-5-resume-tips-including-x-y-z-formula-will-improve-your-odds-of-getting-hired-at-google.html), [Auburn caveat](https://harbert.auburn.edu/blogs/school-of-accountancy/better-resume-formula.html), [Yale OCS uses it](https://ocs.yale.edu/resources/writing-impactful-resume-bullets/) |
| CAR (Context-Action-Result) | Where / what you did / outcome | Western University career centre: context, then a strong past-tense verb on your specific contribution, then a measurable or meaningful result. Results may be non-numeric (feedback, invitation to present). | Short; adds the "why it mattered" context a reader needs. | Context can eat the word budget. | [Western](https://career.uwo.ca/resources/resume_cv/accomplishment_statements.html) |
| PAR / APR | Problem (or Project) / Action / Result | UC San Diego teaches Action + Project + Result; Missouri State teaches Problem-Action-Result; Yale uses A+P+R. | Easy to learn; matches how engineers describe incidents. | "Problem" framing can read as complaint; duplicates CAR. | [UCSD (via search summary)](https://career.ucsd.edu/_files/Resume-tips.pdf), [Missouri State](https://careercenter.missouristate.edu/_Files/WritingResumeAccomplishmnetStatements.pdf), [Yale OCS](https://ocs.yale.edu/resources/writing-impactful-resume-bullets/) |
| STAR | Situation, Task, Action, Result | Interview-answer format. Resume guides compress it: keep one or two snippets per letter, reserve for top achievements. | Good for the story you tell when the bullet is probed. | Too long for a bullet; the "3.4x callbacks" claim found on one blog has no source (unsourced, ignore). | [Levels.fyi](https://www.levels.fyi/blog/applying-star-method-resumes.html) (marketing examples, not engineering), search summary on STAR limits |
| Verb + task + purpose/result | Power verb, identifiable task, purpose/method/result | Purdue and Tri-C variants; UC Davis "Action verb + context = results". | Most flexible; the common denominator of all the above. | Weakest forcing function for a metric. | [Purdue](https://business.purdue.edu/careers/resources/power-verbs-and-skills.php), [UC Davis](https://careercenter.ucdavis.edu/node/371) |

Impact-first vs action-first: no controlled study comparing the two orders was found (unsourced as to which scans faster). Career centres (BU, Syracuse, Harvard) default to verb-first; some recruiter posts advise result-first. One practitioner recruiter says the order of the parts matters less than including all of them ([Random Recruiter, 2026-08-22](https://randomrecruiter.substack.com/p/your-resume-bullets-dont-explain)).

Takeaway: every framework is a verb, a scope or context, and a result. They differ on labels and on whether the metric is mandatory. Gayle Laakmann McDowell's own (Google-era) advice is duty-vs-accomplishment: job title already tells the reader the duties, and she wants what you personally achieved, not team results ([her post](https://www.gayle.com/blog/2013/04/04/how-to-make-your-resume-bullets-jump)).

---

## 2. Reader behaviour

- Initial recruiter scan: about 6 seconds (TheLadders 2012, 30 recruiters, eye tracking) and about 7.4 seconds (2018 follow-up). Roughly 80% of the time went to name, current and previous title/company, dates and education, not bullet text. ([Recruiter.com on 2012](https://www.recruiter.com/i/theladders-reveals-research-reporting-that-resumes-spend-six-seconds-with-a-recruiter/), [HR Dive on 2018](https://www.hrdive.com/news/eye-tracking-study-shows-recruiters-look-at-resumes-for-7-seconds/))
- Caveats: the figure is the keep-or-toss glance, not the whole review; the 2018 report does not state sample size or method detail. ERE's Susan Gygax calls it a "vacuum metric," and notes recruiters spend more time once a resume survives. ([ERE, 2020-10-20](https://www.ere.net/articles/is-the-6-second-resume-scan-a-myth)). A 2025 vendor study reporting 11.2 seconds exists (secondary; not verified). Per-bullet read time: no source found (unsourced).
- Implication: bullets are mostly read in the second pass (recruiter, then hiring manager, then interviewer). The first pass rewards titles, dates, clean sections. A bullet's job is to survive pass two and seed interview questions.
- ATS: it is a database plus workflow, not an auto-rejecter. Greenhouse's own documentation describes an Application Review stage where a recruiter advances or rejects each applicant; auto-reject exists only as employer-configured rules (for example knockout questions). ([Greenhouse support](https://support.greenhouse.io/hc/en-us/articles/4401963991707-Application-review-stage), [summary via Jobscan/Scale](https://scale.jobs/blog/greenhouse-ats-does-it-automatically-reject-your-resume)). The "92% of recruiters confirm no auto-reject" figure comes from a 25-recruiter vendor survey; weak. Layout (tables, columns, text boxes) can break parsing; the "up to 75% data loss" figure is vendor and weakly supported ([myths roundup](https://www.rezi.ai/posts/ats-myths)).
- Hiring managers and interviewers: want what you personally did, not the team. McDowell as above. Interviewers deep-dive resume lines on role, technical decisions, challenges and impact, and ask how a teammate would describe your role ([prep sources, practice-site level](https://prachub.com/interview-questions/resume-deep-dive-technical-decisions-personal-contribution-challenges-impact)).
- Non-engineer screeners: briefed by the hiring team and read through that brief; internal jargon gives them nothing to match ([Formation](https://formation.dev/blog/how-to-write-a-software-engineer-resume-for-recruiters-who-dont-code), vendor blog).

---

## 3. Metrics and honesty

- Real-world baseline is poor: in 500 engineer resumes, only about 1 in 11 bullets had a result number, 42% of resumes had none, and about two-thirds of non-date numbers described size rather than results. Typical bullet about 13 words; almost none above 35; typical resume about 575 words ([RezScore, 2026-10-02](https://blog.rezscore.com/software-engineer-resume-2026/); keyword-match method, estimates).
- No baseline? Use scale (users, requests, services, data volume), frequency, relative deltas ("halved deploy time"), time saved per run, error classes eliminated, team or cross-team scope; mark estimates with "~" and round ([techinterview.org, 2026-04-25, updated 2026-07-12](https://www.techinterview.org/post/3233474604/quantifying-impact-engineering-resume/)). Time-based results like monthly to weekly releases count ([Random Recruiter](https://randomrecruiter.substack.com/p/your-resume-bullets-dont-explain)). Western says non-numeric results are valid.
- When not to use a number: vanity counts (lines of code, PRs reviewed, meetings), team-level outcomes you did not drive ("team revenue grew"), commercially sensitive figures, and intensifiers standing in for a number ("significantly improved"). Not every bullet needs a metric; scope-only bullets are fine ([techinterview.org](https://www.techinterview.org/post/3233474604/quantifying-impact-engineering-resume/)).
- False precision backfires: "73.4%" reads suspicious; "320ms to 84ms" reads concrete (same source). "Improved efficiency by 37%" with no explanation invites questions you may not survive ([Random Recruiter](https://randomrecruiter.substack.com/p/your-resume-bullets-dont-explain)).
- How numbers get probed: baseline ("from what?") and measurement method; own contribution versus team; consistency across retellings ([Dice, 2018-08-15](https://www.dice.com/career-advice/busted-how-interviewers-spot-lies-in-your-resume) covers role and story consistency, not metrics specifically; metric probing itself is from practice-prep sites, so treat it as common practice, not data). Over-claims caught "within about 60 seconds" is a single-blog claim (weak).
- Ownership verbs: "led" and "architected" are the lines interviewers test; a junior who wrote part of a migration should write "contributed substantial portions," not "led" ([techinterview.org](https://www.techinterview.org/post/3233474604/quantifying-impact-engineering-resume/); [Dice](https://www.dice.com/career-advice/busted-how-interviewers-spot-lies-in-your-resume) on title/duty mismatch). A graded verb ladder (built, co-built, contributed to) is a reasonable convention but I found no primary source defining it (unsourced).

---

## 4. Engineering-specific

- Scope and technical depth without a metric: name the component and the constraint (e.g. a partitioning scheme for a time-series store) ([techinterview.org](https://www.techinterview.org/post/3233474604/quantifying-impact-engineering-resume/)).
- Incidents and debugging: pair the action with a time or frequency measure, e.g. MTTR 45 to 8 minutes, root-cause time 22 to 4 minutes ([DevOps/SRE guides](https://resumegeni.com/resume-guides/devops-engineer), illustrative vendor examples, not verified cases). RezScore found testing appears in about 2 in 100 bullets and production or operations work in about 5 in 100, so these are under-represented.
- Trade-offs: no source directly covers this. My inference (marked as such): name the alternative rejected and the reason in the "by doing" clause, in under about 8 words.
- Length: typical 13 words, rarely above 35 (RezScore). Aim for 15 to 25 (this is my synthesis; no primary norm found, unsourced). Career centres cap by lines, not words, but I could not verify specific line rules (Harvard and Waterloo pages gave no such text).
- Verbs and tense: start with an action verb, avoid "Responsible for" / "Assisted with" ([BU, Syracuse via search summary](https://www.bu.edu/eng/files/2022/07/Better-Bullet-Points-for-Resumes.pdf), [Missouri State](https://careercenter.missouristate.edu/_Files/WritingResumeAccomplishmnetStatements.pdf)); past tense for past roles, present for current (university centres via search summary). About a quarter of engineer bullets open with Built / Developed / Designed / Implemented (RezScore); the verb itself matters less than what follows.
- Bullets per role: 3 to 5 is the consensus (Teal, Extern, Adobe: 3 to 6; Hiration 4 to 6), with more for recent roles ([Teal](https://www.tealhq.com/post/how-many-bullet-points-per-job-on-resume), vendor). McDowell: 3 to 5 biggest accomplishments per job ([Dice repost](https://www.dice.com/career-advice/how-to-make-your-resume-bullets-jump)).
- Plain language vs jargon: lead with the outcome in plain words; name the tool only where it explains how the result was achieved; keep acronyms to about two per bullet (a single vendor suggestion, weak). Keep tool names that map to JD keywords somewhere in the bullet or skills.
- Bank vs tailoring: sources disagree (see Section 6). Practical consensus: write plain bullets once, pull 10 to 15 terms from the JD, and reorder or swap bullets and mirror only terms that are truthfully yours (vendor blog; no independent evidence on how much keyword matching affects screening).

---

## 5. Rules of a strong bullet (testable checklist)

1. Starts with a specific past-tense action verb (present tense only for a current role); never "Responsible for", "Helped", "Assisted with". Test: first word is a verb that names an act. [BU, Missouri State, Harvard, Western, RezScore]
2. States your personal contribution, not the team's. Test: delete "we"/"team" and the claim still holds. [McDowell, Yale OCS, techinterview.org]
3. Contains a result or a scope. Test: answers "so what changed or how big was it?" [Bock, Western, Random Recruiter]
4. Result is measurable when a measure exists; otherwise a concrete scale/frequency/time/error-class. Test: a figure or a countable noun appears. [techinterview.org, Yale OCS, Western]
5. Gives a baseline or comparison when you claim a change ("from X to Y", "halved"). Test: no bare "improved" or "optimized". [Bock secondary, Yale OCS, RezScore]
6. Number is defensible: you can state source, method, and period in one sentence. [techinterview.org, Random Recruiter, Dice, prep sources]
7. No false precision; use "~" or round when memory is fuzzy. [techinterview.org]
8. Names the method in "by doing Z" form, so an interviewer has a question to ask. [Bock secondary, Random Recruiter, prep sources]
9. Technical term only where it explains how the result happened; internal project jargon is replaced with plain description. [Random Recruiter, Formation]
10. Ownership verb matches reality; graded for partial work ("contributed to", "co-built"). [techinterview.org, Dice]
11. One idea per bullet, about 15 to 25 words, rarely above 35, max two lines. [RezScore for typical/max; 15-25 is my synthesis]
12. Reads without context about the employer: a stranger can tell the domain, size or constraint. [Western CAR "context", Formation]
13. No vanity numbers (LOC, PRs reviewed, meetings) and no team-level outcomes you did not drive. [techinterview.org]
14. Total 3 to 5 bullets per role, strongest first. [Teal, Adobe, McDowell]

---

## 6. Anti-patterns with examples

| Anti-pattern | Example | Fix |
|---|---|---|
| Duty restated | "Responsible for backend services" | "Reduced X by Y by ..." (rule 3) |
| Vague verb + vague result | "Helped improve application performance" | "Cut p95 API latency from 320ms to 84ms by adding result caching" (Random Recruiter-style critique; example mine) |
| Participation fog | "Participated in a cloud migration" | State your slice and scope (Random Recruiter) |
| Intensifier for number | "Significantly improved reliability" | Use frequency or incident count (techinterview.org) |
| False precision | "Reduced latency by 73.4%" | "~70%" or "320ms to 84ms" (techinterview.org) |
| Team credit | "Team revenue grew $50M" | Attribute your portion or drop it |
| Vanity count | "Reviewed 300 PRs" | Show a result of the review practice |
| Tool dump | "Used Docker, Kubernetes, Redis, Kafka..." in one bullet | One tool, tied to result |
| Over-claimed owner verb | "Architected the backend" (wrote one module) | "Contributed substantial portions of..." |
| Internal jargon | "Fixed the Atlas sync flake" | Describe in plain terms |
| Template stuffing | Every bullet "Accomplished X as measured by Y by doing Z" in the same cadence | Vary structure; formula as checklist, not sentence (Auburn) |

---

## 7. Where sources disagree

- Order: action-first (BU, Syracuse, career centres) vs result-first (some recruiter posts, Bock's X first). No test settles it. Compromise: verb first, number inside the first 12 words.
- Number mandatory? Bock-style says always; techinterview.org and Western say not every bullet. RezScore shows typical engineers rarely do, so a few strong numbers beat many weak ones.
- Reading time: 6 to 7.4 seconds (TheLadders) vs critiques saying that is only the first filter (ERE) vs 20 to 30 seconds (a recruiter blog, unsourced) vs 11.2 (2025 vendor, unverified).
- Tailoring: mirror JD phrasing word-for-word (some vendor sources) vs mirror sparingly and explain impact (others). No independent evidence on keyword-match effect.
- STAR on a resume: some endorse it for every bullet; others limit it to top achievements.
- Bullets per role: 3 to 5 vs 3 to 6 vs 4 to 6.
- Formula authority: Bock's primary was not retrievable here; its attribution to Google recruiters is secondary. Treat "Google says" as "one Google executive said in 2014".

---

## 8. One-page bullet standard (proposal for a ~3-year engineer, reusable)

Structure: `[Verb] [what, in plain words] [by/using method], [result with baseline or scale].`
Target 15 to 25 words, one idea, at most two lines.

Per role (3 to 5 bullets), use this mix:
1. One outcome bullet with a measured result and a baseline.
2. One scale or scope bullet (volume, services, users, team, constraint) when no honest delta exists.
3. One reliability or incident bullet (time-to-detect or fix, recurrence, error class removed).
4. One decision bullet naming a trade-off or alternative rejected (my inference; sources do not cover it).
5. Optional: one collaboration or enablement bullet (docs, tooling, reviews) only if it has a countable outcome.

Reusability rules:
- Write each bullet so it makes sense with no employer context and no internal names. Tools are named only when they explain the result.
- Keep a bank of 2 to 3 variants per achievement: plain-language (recruiter), technical (interviewer), and a one-sentence "defence note" (baseline, method, period, your role). The defence note is not on the resume; it is what you say when asked.
- Tailor by selection and ordering from the bank, plus mirroring 10 to 15 JD terms only where truthful. Do not rewrite facts per JD.

Gate before a bullet is accepted:
- Passes rules 1 to 8 and 10 to 13.
- Number has a documented source (dashboard, post-mortem, PM, or a clearly marked estimate "~").
- Ownership verb matches the defence note.
- No anti-pattern from Section 6.

Verbs by ownership (convention; no primary source, unsourced): Led / Owned (you decided and drove), Built / Designed (you did the bulk), Co-built (shared roughly equally), Contributed to (a part of someone else's work).

---

## Top Pick / Zero-Cost / Fallback

- Top Pick: verb-first, plain-language bullet with the metric and baseline inside the first dozen words, backed by a one-sentence defence note per bullet (rules 1 to 14 above). Basis: the common core of Bock's X-Y-Z, Yale, Western CAR, techinterview.org and RezScore data.
- Zero-Cost Option: use CAR (Western) as a mental checklist and the 14-rule gate; keep a private notes file of baseline, method and period for each number. Costs nothing and needs no tooling.
- Fallback Option: where no honest metric exists, use a scope bullet (volume, services, constraint, time-to-do) and omit the number rather than estimate loosely; label unavoidable estimates with "~".

## Unsourced items (explicit)

- Per-bullet reading time; impact-first vs action-first scan speed; 15 to 25 word target (my synthesis); trade-off bullet pattern (my inference); ownership verb ladder; "3.4x callbacks" claim; "60 seconds" over-claim detection; the 11.2 s and 20 to 30 s reading-time figures beyond the cited secondary mentions.

## Source quality notes

Primary and institutional: Greenhouse support docs, Yale OCS, Western University, ERE (Gygax), Dice (2013 McDowell, 2018), TheLadders via Recruiter.com / HR Dive. Vendor or blog: RezScore, techinterview.org, Random Recruiter, Formation, resume-guide sites, prep sites. UCSD, BU, Missouri State, Purdue and UC Davis content came via search summaries (the BU PDF would not render); re-open them before quoting.
