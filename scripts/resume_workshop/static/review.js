"use strict";
/* Review view: decide the round-4 wording one achievement at a time.
   Loaded before app.js; it uses app.js globals ($, $$, esc, api, S, chip, toast, openModal, switchView,
   loadDraftList, openDraft, lsGet) only when called. Decisions persist to /api/review; the page estimate and the
   built draft both come from /api/compose, so the server stays the single place that assembles a resume. */
window.Review = (() => {
  const R = {
    r4: null, items: [], state: { items: {}, settings: { use_recommended: true, draft: "round4" } },
    cur: null, filter: "all", tone: "all", editing: null, compose: null, evOpen: false, hl: [], saveT: null, composeT: null, checkT: null, unavailable: false,
  };
  // Employer names come from the data home (round4.json "jobs"), never from this file.
  const mainJob = () => R.r4?.jobs?.main?.label || "Main role";
  const earlyJob = () => R.r4?.jobs?.early?.label || "Earlier role";
  const groups = () => [["top", "Top of the page"], ["skills", "Skills"], ["core", `${mainJob()}: on the page`], ["swap", `${mainJob()}: swap-ins`], ["early", earlyJob()], ["projects", "Projects"]];
  const GROUP_NAME = { title: "Title line", summary: "Summary", skills: "Skills", company: "Employer line", projects: "Project" };

  const groupOf = (it) => (it.group === "title" || it.group === "summary" ? "top" : it.group === "skills" ? "skills" : it.group === "company" ? "core"
    : it.group === "experience" ? (it.core ? "core" : "swap") : it.group === "internship" ? "early" : "projects");
  const entry = (id) => R.state.items[id] || {};
  const status = (it) => { const p = entry(it.id).pick; return !p ? "todo" : p === "skip" ? "skipped" : "chosen"; };
  const item = (id) => R.items.find((i) => i.id === id);
  const rec = (it) => it.candidates.find((c) => c.recommended) || it.candidates[0];
  const letter = (c) => String(c.id).toUpperCase();
  const answered = (q) => !!(S.answers[q] || "").trim();
  const inline = (s) => inlineHtml(s);
  const needsOk = (it) => !!it.needs_owner;
  const MULTI = (it) => it.group === "skills" || it.group === "projects";
  const finalReview = () => R.r4?.final_review;
  const visibleChoices = (it) => {
    const fresh = it.candidates.filter((c) => c.edition === "final"), earlier = it.candidates.filter((c) => c.edition !== "final");
    if (!fresh.length) return it.candidates;
    if (R.tone === "earlier") return earlier;
    if (R.tone === "new") return fresh;
    return R.tone === "all" ? [...fresh, ...earlier] : fresh.filter((c) => c.tone === R.tone);
  };

  /* ------------------------------------------------------------ candidates and custom wording */
  function customCand(it) {
    const e = entry(it.id); const lines = e.bullets || (e.text ? [e.text] : []);
    const c = { id: "custom", label: "Your wording", why: "Edited by you.", custom: true };
    if (it.group === "skills") c.lines = lines;
    else if (it.group === "projects") c.lines = lines.map((x) => (x.startsWith("### ") ? { t: "h3", x: x.slice(4) } : { t: "b", x }));
    else if (lines.length > 1) c.bullets = lines;
    else c.text = lines[0] || "";
    return c;
  }
  function linesOf(it, c) {
    if (c.bullets) return c.bullets.slice();
    if (c.lines) return c.lines.map((l) => (typeof l === "string" ? l : (l.t === "h3" ? "### " : "") + l.x));
    return [c.text || ""];
  }
  function bodyHtml(it, c) {
    const g = it.group;
    if (g === "skills") return (c.lines || []).map((l) => { const i = l.indexOf(": "); return i < 0 ? `<div class="row"><span></span><span>${inline(l)}</span></div>` : `<div class="row"><b>${esc(l.slice(0, i))}</b><span>${inline(l.slice(i + 2))}</span></div>`; }).join("");
    if (g === "projects") {
      let h = "", open = false;
      (c.lines || []).forEach((l) => {
        if (l.t === "h3") { if (open) { h += "</ul>"; open = false; } const [n, ...rest] = l.x.split(" | "); h += `<div class="proj">${esc(n)}${rest.length ? ` | <i>${esc(rest.join(" | "))}</i>` : ""}</div>`; }
        else { if (!open) { h += "<ul>"; open = true; } h += `<li>${inline(l.x)}</li>`; }
      });
      return h + (open ? "</ul>" : "");
    }
    if (g === "company") return c.text ? `<div class="desc">${esc(c.text.replace(/^\*|\*$/g, ""))}</div>` : `<span class="muted">No descriptor line</span>`;
    if (g === "summary" || g === "title") return `<p style="margin:0">${inline(c.text || "")}</p>`;
    const list = c.bullets || [c.text || ""];
    return `<ul>${list.map((b) => `<li>${inline(b)}</li>`).join("")}</ul>`;
  }
  function chipsHtml(k, it) {
    if (!k) return "";
    const out = []; const exp = it.group === "experience" || it.group === "internship";
    out.push(chip(k.words + " words", exp && k.words > 36 ? "warn" : "", exp && k.words > 36 ? "Long for one bullet: two printed lines is about 30 words" : ""));
    if (k.bad_numbers.length) out.push(chip("number not in master: " + k.bad_numbers.join(", "), "bad", "This number appears nowhere in MASTER_SOURCE.md"));
    else if (k.has_digits) out.push(chip("numbers are in the master", "good", "Every number appears in MASTER_SOURCE.md (it may still count something else: read the evidence)"));
    k.tells.forEach((t) => out.push(chip("tell word: " + t, "warn")));
    k.patterns.forEach((p) => out.push(chip(p, "warn")));
    if (k.bold_over) out.push(chip(k.bold_spans + " bold spans (max 3)", "warn"));
    if (!k.bold_balanced) out.push(chip("unbalanced **", "bad"));
    return out.join("");
  }

  /* ------------------------------------------------------------ rail */
  function passFilter(it) { return R.filter === "all" || (R.filter === "todo" && status(it) === "todo") || (R.filter === "owner" && needsOk(it)) || (R.filter === "projects" && it.new_project); }
  const queue = () => R.items.filter(passFilter);
  function filterButtons() {
    $$("#rvFilters button[data-f]").forEach((b) => {
      const on = b.dataset.f === R.filter; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on));
    });
  }
  function pickLabel(it) {
    const e = entry(it.id), st = status(it);
    if (st === "skipped") return "Left off";
    if (e.pick === "custom") return "Your wording";
    if (st === "chosen") { const c = it.candidates.find((x) => x.id === e.pick); return c ? (c.id.length === 1 ? letter(c) + " \u00b7 " : "") + c.label : "Chosen"; }
    if (needsOk(it)) return "Waiting for your OK";
    if (it.group === "experience" && !it.core) return "Swap-in, off the page";
    return R.state.settings.use_recommended ? "Default: " + rec(it).label : "Not decided";
  }
  function renderRail() {
    const html = groups().map(([g, label]) => {
      const its = R.items.filter((i) => groupOf(i) === g && passFilter(i)).sort((a, b) => (a.order || 0) - (b.order || 0));
      if (!its.length) return "";
      return `<div class="rv-group"><h4>${esc(label)}</h4>${its.map((it) => `<button class="rv-row" data-id="${esc(it.id)}" aria-current="${it.id === R.cur}"><span class="dot ${status(it)}"></span><span><span class="t">${esc(it.title)}</span><span class="s">${esc(pickLabel(it))}</span></span>${needsOk(it) ? '<span class="flag">NEEDS YOU</span>' : ""}</button>`).join("")}</div>`;
    }).join("");
    $("#rvList").innerHTML = html || `<p class="muted" style="padding:16px">Nothing matches this filter.</p>`;
    updateProgress();
  }
  function updateProgress() {
    const total = R.items.length, done = R.items.filter((i) => status(i) !== "todo").length;
    $("#rvProgressText").textContent = `${done} of ${total} decided`;
    $("#rvProgressBar").style.width = Math.round((done / Math.max(1, total)) * 100) + "%";
    const todo = total - done; $("#rvCount").textContent = todo ? todo : "";
  }

  /* ------------------------------------------------------------ detail */
  function candCard(it, c, n, on) {
    const isEdit = R.editing && R.editing.id === it.id && R.editing.cid === c.id;
    const src = (c.src || []).map((s) => `<button data-act="src" data-src="${esc(s)}" title="Show the master line behind ${esc(s)}">${esc(s)}</button>`).join("");
    const k = c.checks ? { ...c.checks, has_digits: linesOf(it, c).some((x) => /\d/.test(x)) } : null;
    const tone = finalReview()?.tones?.[c.tone];
    const head = `<div class="top"><span class="key">${c.custom ? "\u270e" : n}</span><span class="label">${esc(c.label)}</span>${tone ? chip(tone, "accent") : ""}${c.recommended ? chip(it.new_project ? "Suggested if included" : "Default wording", "") : ""}${c.needs_owner ? chip("needs your OK: " + c.needs_owner, "warn") : ""}</div>`;
    if (isEdit) {
      return `<article class="cand on" data-c="${esc(c.id)}">${head}
        <textarea id="rvEdit" aria-label="Edit the wording" spellcheck="true">${esc(linesOf(it, c).join("\n"))}</textarea>
        <p class="reason">${MULTI(it) || it.group === "experience" ? "One line per bullet." : ""} ${it.group === "projects" ? "Start a project heading with ### ." : ""} Ctrl+B for bold, Ctrl+I for italic. Ctrl+Enter saves, Esc cancels.</p>
        <div class="chips" id="rvEditChips"></div>
        <div class="editor-actions"><button class="primary" data-act="edit-save">Use my wording</button><button data-act="edit-cancel">Cancel</button></div></article>`;
    }
    return `<article class="cand ${c.recommended ? "rec" : ""} ${on ? "on" : ""}" data-c="${esc(c.id)}">${head}
      <div class="text">${bodyHtml(it, c)}</div>
      <div class="chips" ${c.custom ? 'id="rvCustomChips"' : ""}>${chipsHtml(k, it)}</div>
      ${c.why ? `<p class="reason">${esc(c.why)}</p>` : ""}
      <div class="foot"><div class="src">${src}</div><div class="acts"><button data-act="copy">Copy</button><button data-act="edit">Edit</button>${it.group === "summary" ? '<button data-act="summary-only">Apply summary only…</button>' : ""}<button class="use ${on ? "on" : ""}" data-act="pick" aria-pressed="${on}">${on ? "Chosen \u2713" : it.new_project ? "Confirm &amp; use" : "Use this"}</button></div></div></article>`;
  }
  function voiceControls(it, count) {
    if (!it.candidates.some((c) => c.edition === "final")) return "";
    const opt = (k, name) => `<option value="${esc(k)}"${R.tone === k ? " selected" : ""}>${esc(name)}</option>`;
    const tones = Object.entries(finalReview().tones).filter(([k]) => it.candidates.some((c) => c.tone === k));
    const old = it.candidates.some((c) => c.edition !== "final");
    const options = opt("all", "All wording") + (old ? opt("new", "Final pass only") : "") +
      tones.map(([k, v]) => opt(k, v)).join("") + (old ? opt("earlier", "Earlier options") : "");
    const chosen = entry(it.id).pick;
    const hiddenPick = chosen && !["custom", "skip"].includes(chosen) && !visibleChoices(it).some((c) => c.id === chosen);
    return `<div class="voice-controls"><label>Compare wording <select id="rvTone">${options}</select></label>
      <span class="small muted">${count} of ${it.candidates.length} options${hiddenPick ? ` · Saved choice: ${esc(pickLabel(it))} (outside filter)` : ""}</span></div>`;
  }
  function readerNotes(it) {
    const review = finalReview(), notes = review?.notes?.[it.id];
    if (!notes?.length) return "";
    return `<details class="rv-card"><summary>Reader feedback (${notes.length})</summary><div class="body">
      ${notes.map(([id, text]) => `<p><strong>${esc(review.readers.find((r) => r.id === id).role)}:</strong> ${esc(text)}</p>`).join("")}
      <button class="linkbtn" data-act="panel">See all readers and research</button></div></details>`;
  }
  async function report(file) {
    const review = finalReview();
    const permitted = ["reader-packet.md", "synthesis.md", "language-and-projects.md", ...review.readers.map((r) => r.file)];
    if (!permitted.includes(file)) return;
    try {
      const doc = await api("/api/file?path=" + encodeURIComponent(review.folder + file));
      openModal("Final wording review", `<button id="backPanel">Back to reader panel</button><article class="md">${md2html(doc.text)}</article>`);
      $("#backPanel").onclick = panel;
    } catch (e) { toast("Could not open report: " + e.message, true); }
  }
  function panel() {
    const r = finalReview(); if (!r) return;
    openModal(r.title, `<div class="final-panel"><p>${esc(r.scope)}</p><h3>Where to start</h3>
      ${r.guide.map((g) => `<div><button data-item="${esc(g.item)}">${esc(g.title)}</button><p>${esc(g.text)}</p></div>`).join("")}
      <h3>The readers</h3><p class="muted small">Scores are each reader’s overall / role fit / human voice out of ten. They describe the packet, not your next draft.</p>
      ${r.readers.map((p) => `<details class="rv-card"><summary>${esc(p.role)} · ${esc(p.scores.join(" / "))}</summary><div class="body">
        <strong>${esc(p.verdict)}</strong><p>${esc(p.finding)}</p><p>${esc(p.project)}</p><button data-report="${esc(p.file)}">Read full critique</button></div></details>`).join("")}
      <h3>Language research</h3>${r.research.map((s) => `<div><a href="${esc(s.url)}" target="_blank" rel="noreferrer">${esc(s.title)}</a>
        <p>${esc(s.takeaway)} <span class="muted small">${esc(s.strength)}</span></p></div>`).join("")}
      <div class="desk-actions"><button data-report="synthesis.md">Editorial decisions</button><button data-report="language-and-projects.md">Project evidence &amp; sources</button><button data-report="reader-packet.md">What readers saw</button></div></div>`, (e) => {
        const b = e.target.closest("button"); if (!b) return;
        if (b.dataset.report) report(b.dataset.report);
        else if (b.dataset.item) { closeModal(); go(b.dataset.item); }
      });
  }
  function evidenceHtml(it) {
    const hl = new Set(R.hl);
    const ev = (it.evidence || []).map((e) => `<div class="ev ${hl.has(e.id) ? "hl" : ""}"><code>${esc(e.id)}</code><span>${esc(e.text)}</span></div>`).join("");
    const kv = (label, v) => (v && v.length ? `<div class="kv"><b>${label}</b>${Array.isArray(v) ? `<ul>${v.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : esc(v)}</div>` : "");
    return `<details class="rv-card" id="rvEvidence" ${R.evOpen ? "open" : ""}><summary>Evidence behind this</summary><div class="body">${ev}${kv("The strongest verb the evidence allows", it.ceiling)}${kv("Keep out", it.avoid)}${kv("If you are asked about it", it.defence)}</div></details>`;
  }
  function slotsHtml(it) {
    const qs = (it.unlock || []).map((u) => { const q = S.bank.questions.find((x) => x.id === u.q); return q ? { u, q } : null; }).filter(Boolean);
    if (!qs.length) return "";
    return `<div class="rv-slots"><h3 class="small muted" style="margin:4px 0 8px;text-transform:uppercase;letter-spacing:.6px;font-weight:600">Make it stronger: facts only you have</h3>${qs.map(({ u, q }) => `<div class="slot ${answered(q.id) ? "done" : ""}" data-q="${esc(q.id)}"><div class="qtext">${esc(u.ask || q.q)}</div>${u.template ? `<div class="tpl">${esc(u.template)}</div>` : ""}<p class="muted small" style="margin:0">${esc(q.matters || "")}</p><textarea data-q="${esc(q.id)}" ${S.answersLoaded ? "" : "disabled"} aria-label="Your answer" placeholder="Your answer (saved as you type). Nothing is added to a resume until you write it in.">${esc(S.answers[q.id] || "")}</textarea><button class="linkbtn small" data-act="goto-q" data-q="${esc(q.id)}" style="justify-self:start">Open in Questions</button></div>`).join("")}</div>`;
  }
  function coverageHtml(it) {
    if (it.group !== "skills" || !R.compose) return "";
    const u = R.compose.skills_uncovered || [];
    return `<div class="rv-owner" style="${u.length ? "" : "background:var(--good-soft)"}"><strong style="${u.length ? "" : "color:var(--good)"}">${u.length ? `${u.length} skills with no bullet behind them` : "Every skill is named in a bullet on the page"}.</strong> ${u.length ? `Nothing on the page below names: ${u.map(esc).join(", ")}. An interviewer may probe these. Either pick a bullet that shows them (a swap-in or another wording) or trim the row. <span class="muted">This matches each skill's own words, so a synonym can show here by mistake.</span>` : ""}</div>`;
  }
  function renderDetail() {
    const it = item(R.cur); const root = $("#rvMain");
    if (!it) { root.innerHTML = `<div class="rv-empty"><div><h2>${R.items.length ? "No decisions in this filter" : "No wording to review yet"}</h2><p>${R.items.length ? "Choose All to see the complete queue." : "You can still write a draft in the editor."}</p></div></div>`; return; }
    const visible = queue(), e = entry(it.id), idx = visible.indexOf(it), on = e.pick;
    const list = R.items.filter((i) => groupOf(i) === groupOf(it)).sort((a, b) => (a.order || 0) - (b.order || 0));
    let cards = "";
    if (on === "custom") cards += candCard(it, customCand(it), "", true);
    const choices = visibleChoices(it);
    cards += choices.map((c, i) => candCard(it, c, i + 1, on === c.id)).join("");
    const gl = groupOf(it) === "swap" ? `${mainJob()}: swap-in` : it.group === "experience" ? mainJob() : it.group === "internship" ? earlyJob() : GROUP_NAME[it.group] || it.group;
    root.innerHTML = `<div class="rv-col">
      <header class="rv-head">
        <div class="row1"><h2>${esc(it.title)}</h2><div class="nav"><button data-act="prev" aria-label="Previous item" ${idx <= 0 ? "disabled" : ""}>\u2191</button><button data-act="next" aria-label="Next item" ${idx >= visible.length - 1 ? "disabled" : ""}>\u2193</button></div></div>
        <div class="chips">${chip(gl, "")}${it.group === "experience" ? chip(it.core ? "On the page by default" : "Swap-in", it.core ? "good" : "") : ""}${on === "skip" ? chip("Left off the page", "warn") : ""}<span class="muted small" style="margin-left:4px">${list.indexOf(it) + 1} of ${list.length} in this group</span></div>
        <p class="why">${esc(finalReview()?.guide.find((g) => g.item === it.id)?.text || it.why || "")}</p>
        ${it.needs_owner ? `<div class="rv-owner"><strong>Needs your OK.</strong> ${esc(it.needs_owner)} It stays off the built page until you choose a wording here.</div>` : ""}
        <div class="rv-keys"><span><kbd>\u2191</kbd> <kbd>\u2193</kbd> move</span><span><kbd>1</kbd>\u2013<kbd>${Math.min(9, choices.length)}</kbd> choose visible wording</span><span><kbd>E</kbd> edit</span><span><kbd>S</kbd> leave off</span><span><kbd>N</kbd> next undecided</span></div>
      </header>
      ${readerNotes(it)}${voiceControls(it, choices.length)}
      <div class="rv-cands">${cards}</div>
      ${coverageHtml(it)}
      <div style="display:flex;gap:8px;flex-wrap:wrap">${on ? `<button data-act="clear">Clear my choice</button>` : ""}<button data-act="skip">${on === "skip" ? "Put it back in play" : "Leave this off the page"}</button></div>
      ${evidenceHtml(it)}${slotsHtml(it)}</div>`;
    if (R.editing && R.editing.id === it.id) { const ta = $("#rvEdit"); if (ta) { ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); ta.style.height = ta.scrollHeight + 4 + "px"; liveChecks(); } }
    else if (on === "custom") checkCustom(it);
  }
  async function checkCustom(it) {
    const lines = linesOf(it, customCand(it)).map((l) => l.replace(/^### /, ""));
    try { const k = await api("/api/check", { lines }); k.has_digits = lines.some((x) => /\d/.test(x)); const box = $("#rvCustomChips"); if (box) box.innerHTML = chipsHtml(k, it); } catch (e) { /* chips are a convenience */ }
  }

  /* ------------------------------------------------------------ footer: page estimate and build */
  function initFoot() {
    $("#rvFoot").innerHTML = `<div class="line"><span>Page estimate</span><span id="rvEst">...</span></div><div class="rv-meter" id="rvMeter"><span style="width:0"></span></div>
      <div class="line"><span id="rvIn"></span><span id="rvOut"></span></div>
      <label class="chk"><input type="checkbox" id="rvUseRec"><span>Fill what I have not decided with the recommended wording. Swap-ins and items that need your OK stay off.</span></label>
      <div class="buildrow"><input type="text" id="rvDraft" aria-label="Draft name" spellcheck="false"><button class="primary" id="rvBuild">Build resume</button></div>
      <p class="muted small" style="margin:0">Builds a draft from your choices and opens it in the Workshop with the real PDF. The estimate counts printed lines; the PDF shrinks type a little (never under 9pt) to fit one page.</p>`;
    $("#rvUseRec").checked = R.state.settings.use_recommended; $("#rvDraft").value = R.state.settings.draft || "round4";
  }
  function updateFoot() {
    const c = R.compose; if (!c) return;
    $("#rvEst").textContent = `about ${c.est_lines} of ${c.capacity} lines`;
    const m = $("#rvMeter"); m.classList.toggle("over", c.est_lines > c.capacity); m.firstElementChild.style.width = Math.min(100, Math.round((c.est_lines / c.capacity) * 100)) + "%";
    $("#rvIn").textContent = `${c.included.length} items on the page`;
    $("#rvOut").textContent = `${c.optional.length} swap-ins off${c.owner.length ? ` \u00b7 ${c.owner.length} need your OK` : ""}${c.pending.length ? ` \u00b7 ${c.pending.length} undecided` : ""}`;
  }

  /* ------------------------------------------------------------ persistence */
  function persist() { clearTimeout(R.saveT); R.saveT = setTimeout(persistNow, 400); }
  let reviewWrites = Promise.resolve();
  function persistNow() {
    clearTimeout(R.saveT);
    const data = structuredClone(R.state);
    reviewWrites = reviewWrites.then(async () => {
      try { await api("/api/review", data); return true; }
      catch (e) { toast("Could not save your choices: " + e.message, true); return false; }
    });
    return reviewWrites;
  }
  function refreshCompose() {
    clearTimeout(R.composeT);
    R.composeT = setTimeout(async () => {
      try { const r = await api("/api/compose", { state: { items: R.state.items, settings: R.state.settings }, use_recommended: R.state.settings.use_recommended, base: lsGet("rw-base", "general") }); R.compose = r.report; updateFoot(); const cur = item(R.cur); if (cur && cur.group === "skills" && !R.editing && !document.activeElement.matches("textarea")) renderDetail(); }
      catch (e) { /* the estimate is a convenience; the build reports real errors */ }
    }, 250);
  }
  function changed(full) {
    persist(); refreshCompose();
    if (!queue().some((it) => it.id === R.cur)) { R.cur = queue()[0]?.id || null; R.tone = "all"; }
    renderRail(); if (full !== false) renderDetail();
  }

  /* ------------------------------------------------------------ actions */
  function go(id) {
    if (!item(id)) return;
    if (!passFilter(item(id))) { R.filter = "all"; filterButtons(); }
    R.cur = id; R.tone = "all"; R.editing = null; R.evOpen = false; R.hl = [];
    lsSet("rw-review-cur", id); renderRail(); renderDetail(); $("#rvMain").scrollTop = 0;
    const row = $(`#rvList .rv-row[data-id="${CSS.escape(id)}"]`); if (row) row.scrollIntoView({ block: "nearest" });
  }
  function step(d) { const list = queue(), i = list.findIndex((x) => x.id === R.cur); const n = list[i + d]; if (n) go(n.id); }
  function nextTodo() { const list = queue(), i = list.findIndex((x) => x.id === R.cur); const order = list.slice(i + 1).concat(list.slice(0, i)); const n = order.find((x) => status(x) === "todo"); if (n) go(n.id); else toast("No other undecided items in this filter."); }
  function setPick(id, pick, extra) {
    const cur = entry(id);
    const it = item(id);
    if (it.new_project && pick && pick !== "skip" && (cur.pick !== pick || pick === "custom") &&
        !confirm(`${it.needs_owner}\n\nInclude this wording as your own project claim?`)) return false;
    if (pick !== null && cur.pick === pick && pick !== "custom") pick = null;
    if (pick === null) delete R.state.items[id]; else R.state.items[id] = { pick, ...(extra || {}) };
    changed();
    return true;
  }
  function startEdit(it, cid) { R.editing = { id: it.id, cid }; renderDetail(); }
  function saveEdit(it) {
    const ta = $("#rvEdit"); if (!ta) return;
    const lines = ta.value.split("\n").map((l) => l.trim()).filter(Boolean);
    if (!lines.length) { toast("Nothing to save.", true); return; }
    const single = ["summary", "title", "company"].includes(it.group);
    const before = R.editing;
    R.editing = null;
    if (!setPick(it.id, "custom", single ? { text: lines.join(" ") } : { bullets: lines })) R.editing = before;
  }
  function liveChecks() {
    clearTimeout(R.checkT);
    R.checkT = setTimeout(async () => {
      const ta = $("#rvEdit"); if (!ta) return; const it = item(R.cur);
      const lines = ta.value.split("\n").map((l) => l.trim().replace(/^### /, "")).filter(Boolean);
      try { const k = await api("/api/check", { lines }); k.has_digits = lines.some((x) => /\d/.test(x)); const box = $("#rvEditChips"); if (box) box.innerHTML = chipsHtml(k, it); } catch (e) { /* chips are a convenience */ }
    }, 220);
  }
  async function build() {
    const name = ($("#rvDraft").value || "round4").trim(); R.state.settings.draft = name;
    if (!/^[A-Za-z0-9][A-Za-z0-9_.\- ]{0,59}$/.test(name)) { toast("Draft name: letters, digits, space, dot, dash or underscore.", true); return; }
    try {
      if (S.dirty && !await save()) return;
      const exists = (await api("/api/drafts")).some((d) => d.name === name);
      const revision = exists ? (await api("/api/draft?name=" + encodeURIComponent(name))).revision : "";
      if (exists && !confirm(`Rebuild "${name}" from Review choices? This replaces editor-only grouping, wording and bullet exclusions. To change only the summary, use Apply summary only instead.`)) return;
      if (!await persistNow()) return;
      const r = await api("/api/compose", { state: { items: R.state.items, settings: R.state.settings }, use_recommended: R.state.settings.use_recommended, base: lsGet("rw-base", "general"), save_as: name, revision });
      await loadDraftList(name); await openDraft(name); switchView("workshop");
      toast(`Built "${name}": ${r.report.included.length} items, about ${r.report.est_lines} lines. Check the preview for one page.`);
    } catch (e) { toast("Build failed: " + e.message, true); }
  }
  function about() {
    const f = R.r4.format || {}, li = (a) => `<ul>${(a || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
    const res = (R.r4.research || []).map((r) => `<li><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.title)}</a><br><span class="muted small">${esc(r.takeaway)} <em>${esc(r.strength)}</em></span></li>`).join("");
    openModal("About round 4", `<p class="muted">${esc(R.r4.about || "")}</p><h3 style="margin:12px 0 4px;font-size:14px">${esc(f.title || "House format")}</h3>${li(f.rules)}<h3 style="margin:12px 0 4px;font-size:14px">Taken from ${esc(f.reference_name || "the reference")} resume</h3>${li(f.from_reference)}<h3 style="margin:12px 0 4px;font-size:14px">Not taken</h3>${li(f.not_from_reference)}<h3 style="margin:12px 0 4px;font-size:14px">Research behind it (web, 2026)</h3><ul>${res}</ul>`);
  }

  /* ------------------------------------------------------------ events */
  async function applySummaryOnly(text) {
    const name = $("#rvDraft").value.trim();
    if (!name || !confirm(`Replace only the summary in the existing draft "${name}"? Its projects, bullets and Review choices stay as they are.`)) return;
    try {
      if (S.dirty && !await save()) return;
      const d = await api("/api/draft?name=" + encodeURIComponent(name)), md = d.md, nl = md.includes("\r\n") ? "\r\n" : "\n";
      const heads = [...md.matchAll(/^## ([^\r\n]+)(?:\r?\n|$)/gm)];
      const i = heads.findIndex((h) => /^(?:(?:professional|career) )?(?:summary|profile)$/i.test(h[1].trim()));
      const at = i < 0 ? (heads[0]?.index ?? md.length) : heads[i].index + heads[i][0].length;
      const end = i < 0 ? at : (heads[i+1]?.index ?? md.length);
      const before = md.slice(0,at), after = md.slice(end);
      const replacement = (before.endsWith("\n") ? "" : nl) + (i < 0 ? "## Summary"+nl : "") + text + nl + (after ? nl : "");
      await api("/api/draft", {name, md:before+replacement+after, revision:d.revision});
      await openDraft(name); switchView("workshop"); Studio.pane("editor");
      S.undo.push(md); $("#undoBtn").disabled = false;
      toast(`Updated only the summary in "${name}". Undo restores the previous version.`);
    } catch (e) { toast("Could not update the summary: " + e.message, true); }
  }
  function onDetailClick(e) {
    const b = e.target.closest("button[data-act]"); if (!b) return; const it = item(R.cur); if (!it) return;
    const act = b.dataset.act, card = b.closest(".cand"), cid = card ? card.dataset.c : null;
    if (act === "pick") { if (cid === "custom") return; setPick(it.id, cid); }
    else if (act === "panel") panel();
    else if (act === "edit") startEdit(it, cid);
    else if (act === "edit-save") saveEdit(it);
    else if (act === "edit-cancel") { R.editing = null; renderDetail(); }
    else if (act === "summary-only") applySummaryOnly((cid === "custom" ? customCand(it) : it.candidates.find((x) => x.id === cid)).text);
    else if (act === "copy") { const c = cid === "custom" ? customCand(it) : it.candidates.find((x) => x.id === cid); navigator.clipboard.writeText(linesOf(it, c).map(plainInline).join("\n")).then(() => toast("Copied"), () => toast("Copy blocked by the browser", true)); }
    else if (act === "skip") setPick(it.id, "skip");
    else if (act === "clear") { delete R.state.items[it.id]; changed(); }
    else if (act === "prev") step(-1); else if (act === "next") step(1);
    else if (act === "src") { R.evOpen = true; R.hl = [b.dataset.src]; renderDetail(); const ev = $("#rvEvidence"); if (ev) ev.scrollIntoView({ block: "center" }); }
    else if (act === "goto-q") { $("#questionFilter").value = "all"; switchView("questions"); const q = document.getElementById("q-" + b.dataset.q); if (q) $("textarea", q).focus(); }
  }
  function onKey(e) {
    if (!$("#v-review").classList.contains("on") || !R.cur) return;
    const t = e.target, typing = t.matches("input, textarea, select");
    if (t.id === "rvEdit") { if (formatShortcut(e,false)) return; if (e.key === "Escape") { R.editing = null; renderDetail(); } else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); saveEdit(item(R.cur)); } return; }
    if (typing || e.ctrlKey || e.metaKey || e.altKey || !$("#modal").hidden) return;
    const it = item(R.cur), k = e.key.toLowerCase();
    if (k === "arrowdown" || k === "j") { e.preventDefault(); step(1); }
    else if (k === "arrowup" || k === "k") { e.preventDefault(); step(-1); }
    else if (/^[1-9]$/.test(k) && visibleChoices(it)[+k - 1]) { e.preventDefault(); setPick(it.id, visibleChoices(it)[+k - 1].id); }
    else if (k === "s") { e.preventDefault(); setPick(it.id, "skip"); }
    else if (k === "n") { e.preventDefault(); nextTodo(); }
    else if (k === "e") { e.preventDefault(); const p = entry(it.id).pick, choices = visibleChoices(it); const c = choices.find((c) => c.id === p) || choices.find((c) => c.recommended) || choices[0]; if (p === "custom" || c) startEdit(it, p === "custom" ? p : c.id); }
  }

  /* ------------------------------------------------------------ init */
  async function init(bank) {
    R.r4 = bank.round4 || null; R.items = R.r4 ? R.r4.items : [];
    $("#rvPanel").hidden = !finalReview(); $("#rvProjects").hidden = !R.items.some((it) => it.new_project);
    $("#rvList").addEventListener("click", (e) => { const b = e.target.closest(".rv-row"); if (b) go(b.dataset.id); });
    $("#rvMain").addEventListener("click", onDetailClick);
    $("#rvMain").addEventListener("change", (e) => {
      if (e.target.id !== "rvTone") return;
      R.tone = e.target.value; R.editing = null; renderDetail(); $("#rvTone").focus({preventScroll:true});
    });
    $("#rvMain").addEventListener("input", (e) => {
      const t = e.target;
      if (t.id === "rvEdit") { liveChecks(); t.style.height = "auto"; t.style.height = t.scrollHeight + 4 + "px"; return; }
      if (t.matches("textarea[data-q]")) { S.answers[t.dataset.q] = t.value; t.closest(".slot").classList.toggle("done", !!t.value.trim()); updateQCount(); scheduleAnswersSave(); }
    });
    $("#rvFilters").addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      if (b.id === "rvAbout") { about(); return; }
      if (b.id === "rvPanel") { panel(); return; }
      R.filter = b.dataset.f; filterButtons();
      const current = item(R.cur);
      if (!current || !passFilter(current)) { R.cur = queue()[0]?.id || null; R.tone = "all"; R.editing = null; R.hl = []; R.evOpen = false; }
      renderRail(); renderDetail();
      if (matchMedia("(max-width:1000px)").matches && !$("#rv").classList.contains("queue-open")) $("#rvQueueToggle").click();
    });
    document.addEventListener("keydown", onKey);
    if (!R.items.length) { $("#rvMain").innerHTML = ""; renderDetail(); initFoot(); return; }
    try { const s = await api("/api/review"); R.state = { items: s.items || {}, settings: { use_recommended: true, draft: "round4", ...(s.settings || {}) } }; }
    catch (e) {
      R.unavailable = true; $(".rv-rail").inert = true;
      $("#rvMain").innerHTML = `<p class="empty-state">Could not load your saved decisions. Reload before editing. ${esc(e.message)}</p>`; return;
    }
    initFoot();
    $("#rvUseRec").addEventListener("change", (e) => { R.state.settings.use_recommended = e.target.checked; changed(false); });
    $("#rvDraft").addEventListener("input", (e) => { R.state.settings.draft = e.target.value; persist(); });
    $("#rvBuild").addEventListener("click", build);
    const saved = lsGet("rw-review-cur", ""); R.cur = item(saved) ? saved : R.items[0].id;
    filterButtons(); renderRail(); renderDetail(); refreshCompose();
  }
  function show() { if (R.items.length && !R.unavailable) { renderRail(); if (!R.editing) renderDetail(); } }
  function bulletOptions(section, heading) {
    if (R.unavailable) return [];
    const project = /project/i.test(section), projectKey = (s) => norm(s.split("|")[0].replace(/^### /, "").replace(/\s*\(private\)/i, "")).toLowerCase();
    const groups = [];
    for (const it of R.items) {
      if (project ? it.group !== "projects" : !["experience", "internship"].includes(it.group) || !it.job || !heading.toLowerCase().includes(it.job)) continue;
      const e = entry(it.id);
      if (it.needs_owner && (!e.pick || e.pick === "skip")) continue;
      const candidates = [...it.candidates];
      if (e.pick === "custom") candidates.unshift(customCand(it));
      if (project && !candidates.some((c) => (c.lines || []).some((l) => l.t === "h3" && projectKey(l.x) === projectKey(heading)))) continue;
      const seen = new Set(), options = [];
      candidates.sort((a,b) => Number(b.id === e.pick) - Number(a.id === e.pick));
      for (const c of candidates) {
        if (c.needs_owner && c.id !== e.pick) continue;
        const texts = project ? (c.lines || []).filter((l) => l.t === "b").map((l) => l.x) : linesOf(it, c);
        for (const text of texts) {
          const key = bulletKey(text); if (!key || seen.has(key)) continue;
          seen.add(key); options.push({text, label: c.label + (c.id === e.pick ? " (your review choice)" : "")});
        }
      }
      if (options.length) groups.push({title: it.title, options});
    }
    return groups;
  }
  return { init, show, go, bulletOptions };
})();
