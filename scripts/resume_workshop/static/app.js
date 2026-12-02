"use strict";
/* Resume Workshop front end. No libraries. Talks to serve.py on the same origin. */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const S = {
  bank: null, name: "", doc: null, mode: "struct", undo: [], dirty: false,
  saveT: null, renderT: null, rendering: false, renderAgain: false, exporting: false,
  template: "original", typography: {}, typeBusy: false, missingTemplate: "", revision: "", savedMd: "", exactMd: null, previewed: "", view: "", opening: 0,
  lastFocus: null, drift: [], reg: [], bankTab: "bullets", files: [], libPath: "", answers: {}, answersT: null,
  ownerNotes: "", notesLoaded: false, notesDirty: false, notesT: null, notesRevision: 0, answersLoaded: false,
};

/* ---------------------------------------------------------------- basics */
function lsGet(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : v; } catch (e) { return d; } }
function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode: fine */ } }

let toastT = null;
function toast(msg, err) {
  const t = $("#toast"); t.textContent = msg; t.className = "toast" + (err ? " err" : "");
  clearTimeout(toastT); toastT = setTimeout(() => { t.textContent = ""; }, err ? 9000 : 4500);
}

const revisions = new Map();
async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  if (opt.headers && revisions.has(path)) opt.headers["If-Match"] = revisions.get(path);
  const r = await fetch(path, opt);
  let data = null;
  try { data = await r.json(); } catch (e) { /* not json */ }
  if (!r.ok) throw new Error((data && data.error) || r.statusText);
  if (r.headers.has("ETag")) revisions.set(path, r.headers.get("ETag"));
  return data;
}

/* ---------------------------------------------------------------- markdown <-> structure */
const interestTitle = (name) => /^(?:(?:personal )?interests?|hobbies|(?:hobbies (?:&|and) interests|interests (?:&|and) hobbies))$/i.test(name.trim());
const interestList = (s) => interestTitle(s.name) && s.lines.every((l) => l.t === "p" || l.t === "b");
const interestParts = (x) => x.split(/\s*[,;\u00b7]\s*/);

function expandInterests(section) {
  if (interestList(section)) section.lines = section.lines.flatMap((l) => l.t === "p" ? interestParts(l.x).map((x) => ({t:"p", x})) : [l]);
}
function parseMd(md) {
  const raw = md.split("\n").map((l) => l.replace(/\s+$/, ""));
  const head = []; let i = 0;
  while (i < raw.length && head.length < 3 && !raw[i].startsWith("## ")) { if (raw[i].trim() && !raw[i].startsWith("#")) head.push(raw[i].trim()); i++; }
  while (head.length < 3) head.push("");
  const sections = []; let cur = null;
  for (; i < raw.length; i++) {
    const l = raw[i];
    if (l.startsWith("## ")) { cur = { name: l.slice(3).trim(), lines: [] }; sections.push(cur); }
    else if (cur && l.trim()) {
      const off = /^<!-- workshop:off (.*) -->$/.exec(l.trim());
      if (off) cur.lines.push({t: "b", x: off[1].replace(/&gt;/g, ">").replace(/&lt;/g, "<").replace(/&amp;/g, "&"), off: true});
      else if (l.startsWith("### ")) cur.lines.push({ t: "h3", x: l.slice(4).trim() });
      else if (l.startsWith("#### ") || l === "####") cur.lines.push({ t: "h4", x: l.slice(5).trim() });
      else if (/^[-•] /.test(l)) cur.lines.push({ t: "b", x: l.slice(2).trim() });
      else cur.lines.push({ t: "p", x: l.trim() });
    }
  }
  sections.forEach(expandInterests);
  return { name: head[0], title: head[1], contact: head[2], sections };
}
function toMd(d) {
  const out = [d.name, d.title, d.contact, ""];
  const bullet = (l) => l.off ? "<!-- workshop:off " + l.x.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") + " -->" : "- " + l.x;
  d.sections.forEach((s) => {
    if (interestList(s)) {
      const entries = s.lines.filter((l) => l.x.trim());
      if (!entries.length) return;
      out.push("## " + s.name);
      const plain = [];
      const flush = () => { if (plain.length) out.push(plain.splice(0).join(", ")); };
      for (const l of entries) {
        if (l.t === "b") { flush(); out.push(bullet(l)); } else plain.push(l.x.trim());
      }
      flush(); out.push("");
      return;
    }
    out.push("## " + s.name);
    s.lines.forEach((l, i) => {
      if (l.t === "h3") { if (i > 0) out.push(""); out.push("### " + l.x); }
      else if (l.t === "h4") out.push("#### " + (l.x.trim() || "Untitled project"));
      else if (l.t === "b") out.push(bullet(l));
      else out.push(l.x);
    });
    out.push("");
  });
  return out.join("\n").replace(/\n{3,}/g, "\n\n").replace(/\s+$/, "") + "\n";
}
const currentMd = () => (!S.dirty ? S.savedMd : S.mode === "md" ? $("#mdArea").value : S.exactMd ?? toMd(S.doc));
const norm = (s) => s.replace(/\s+/g, " ").trim();
function emphasisPairs(text) {
  const pairs = [], stack = [];
  for (const m of text.matchAll(/\*+/g)) {
    let pos = m.index, n = m[0].length;
    const opens = /\S/.test(text[pos+n] || ""), closes = pos > 0 && (/\S/.test(text[pos-1]) || (n >= 2 && !opens));
    if (n > 6 || (n > 3 && !(opens && closes && stack.length))) continue;
    while (closes && stack.length && n) {
      const last = stack[stack.length-1], size = Math.min(2,n,last.size);
      last.size -= size; pairs.push({start:last.start+last.size,end:pos,size});
      if (!last.size) stack.pop();
      n -= size; pos += size;
    }
    if (opens && n > 0 && n <= 3) stack.push({start:pos,size:n});
  }
  return pairs;
}
function inlineRuns(text) {
  const marks = emphasisPairs(text).flatMap(({start,end,size}) => [[start,size],[end,size]]).sort((a,b) => a[0]-b[0]);
  const runs = []; let start = 0, style = 0;
  for (const [pos,size] of marks) {
    if (pos > start) runs.push([text.slice(start,pos),style,start]);
    style ^= size; start = pos+size;
  }
  if (start < text.length) runs.push([text.slice(start),style,start]);
  return runs;
}
const plainInline = (s) => inlineRuns(s).map(([v]) => v).join("");
const inlineHtml = (s) => inlineRuns(s).map(([v,style]) => {
  let html = esc(v); if (style & 1) html = `<em>${html}</em>`; if (style & 2) html = `<strong>${html}</strong>`; return html;
}).join("");
const bulletKey = (s) => norm(plainInline(s)).toLowerCase();
const isHeading = (l) => l.t === "h3" || l.t === "h4";
const isExperience = (s) => /experience|employment|work history/i.test(s.name);

/* ---------------------------------------------------------------- lint (mirrors the research on AI-sounding text) */
let masterNums = new Set();
const NUM_RE = /\d[\d,]*(?:\.\d+)?/g;
const cleanNum = (n) => n.replace(/,/g, "").replace(/\.$/, "");
function chip(text, cls, title) { return `<span class="chip ${cls || ""}"${title ? ` title="${esc(title)}"` : ""}>${esc(text)}</span>`; }

function motifCounts() {
  const lint = (S.bank && S.bank.lint) || {}; const motifs = lint.motifs || []; const c = {};
  S.doc.sections.forEach((s) => s.lines.forEach((l) => {
    if (isHeading(l) || l.off) return; const lc = l.x.toLowerCase();
    motifs.forEach((m) => { if (lc.includes(m)) c[m] = (c[m] || 0) + 1; });
  }));
  return c;
}
function lintLine(l, secName, counts) {
  if (isHeading(l) || l.off) return "";
  const lint = (S.bank && S.bank.lint) || {}; const x = l.x; const lc = x.toLowerCase(); const out = [];
  const isSkills = /skill/i.test(secName);
  if (!isSkills) {
    const plain = plainInline(x); const w = plain.trim().split(/\s+/).filter(Boolean).length; const max = lint.max_words || 42;
    out.push(chip(w + " words", w > max ? "warn" : "", w > max ? "Long for one bullet; the research norm is about 35" : ""));
    const spans = (x.match(/\*\*/g) || []).length / 2; if (spans > 3) out.push(chip(spans + " bold spans (max 3)", "warn", "Bold only the system, the key technology and the headline number"));
    const bad = []; (plain.match(NUM_RE) || []).forEach((n) => { const k = cleanNum(n); if (!/^(19|20)\d\d$/.test(k) && !masterNums.has(k)) bad.push(n); });
    if (bad.length) out.push(chip("number not in master: " + bad.join(", "), "bad", "This number appears nowhere in MASTER_SOURCE.md"));
  }
  (lint.tell_words || []).forEach((w) => { if (new RegExp("\\b" + w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b", "i").test(x)) out.push(chip("tell word: " + w, "warn", "Overused in AI-sounding resumes")); });
  (lint.tell_patterns || []).forEach((p) => { if (lc.includes(p.toLowerCase())) out.push(chip(p.trim() === "—" ? "em dash" : "pattern: " + p.trim(), "warn")); });
  Object.keys(counts).forEach((m) => { if (counts[m] > 1 && lc.includes(m)) out.push(chip(`"${m}" used ${counts[m]} times on the page`, "warn", "A repeated catchphrase reads as a template")); });
  S.drift.forEach((d) => { if (d.tag === "metric_binding" && d.text && x.startsWith(d.text.slice(0, 40))) out.push(chip("check: " + d.msg.replace(/: tie it.*$/, ""), "warn", d.msg)); });
  return out.join("");
}
function refreshChips() {
  const counts = motifCounts();
  $$("#structEd .ln").forEach((el) => {
    const s = S.doc.sections[+el.dataset.si]; if (!s) return; const l = s.lines[+el.dataset.li]; if (!l) return;
    $(".chips", el).innerHTML = lintLine(l, s.name, counts);
  });
}

/* ---------------------------------------------------------------- editor */
const TY = { b: "•", h3: "H", h4: "P", p: "¶" };
const NEXT_TY = { b: "p", p: "h3", h3: "b", h4: "p" };
function groupEnd(lines, index, wholeRole = false) {
  let end = index+1;
  while (end < lines.length && lines[end].t !== "h3" && (wholeRole || lines[end].t !== "h4")) end++;
  return end;
}
function parentHeading(lines, index, roleOnly = false) {
  for (let i=index; i>=0; i--) if (lines[i].t === "h3" || (!roleOnly && lines[i].t === "h4")) return i;
  return -1;
}
function projectAssignment(section, li) {
  if (!isExperience(section)) return "";
  const lines = section.lines, role = parentHeading(lines, li, true);
  if (role < 0) return "";
  const current = parentHeading(lines, li), options = [];
  for (let i=role+1; i<groupEnd(lines, role, true); i++) {
    if (lines[i].t === "h4") options.push(`<option value="${i}"${i === current ? " selected" : ""}>${esc(lines[i].x.split(" | ")[0] || "Untitled project")}</option>`);
  }
  return options.length ? `<label class="project-assignment">Project <select data-project-to aria-label="Project for this bullet"><option value="${role}">Role-wide</option>${options.join("")}</select></label>` : "";
}
function lineHtml(l, si, li) {
  const section = S.doc.sections[si], work = isExperience(section), choices = work || /projects/i.test(section.name);
  const workHead = work && isHeading(l);
  return `<div class="ln ${l.t}${l.off ? " left-out" : ""}" data-si="${si}" data-li="${li}">
    ${workHead ? `<span class="ty" title="${l.t === "h4" ? "Project under this role" : "Role heading"}">${TY[l.t]}</span>` : `<button class="ty" data-act="ty" title="Change line type: bullet, heading, plain text" aria-label="Change line type">${TY[l.t]}</button>`}
    <textarea rows="1" data-si="${si}" data-li="${li}" aria-label="${l.t === "h4" ? "Project name" : "Resume line"}" spellcheck="true">${esc(l.x)}</textarea>
    <div class="tools"><button data-act="up" aria-label="Move up">↑</button><button data-act="down" aria-label="Move down">↓</button><button data-act="bold" aria-label="Bold the selected words" title="Bold (Ctrl+B)">B</button><button data-act="italic" aria-label="Italicize the selected words" title="Italic (Ctrl+I)"><i>I</i></button><button data-act="dup" aria-label="Duplicate">⧉</button><button data-act="del" aria-label="${workHead ? (l.t === "h4" ? "Remove project heading" : "Remove role") : "Delete line"}">✕</button></div>
    ${workHead ? `<div class="heading-controls">${l.t === "h3" ? '<button data-act="new-project">+ Project under this role</button>' : '<button data-act="project-bullet">+ Bullet in this project</button>'}</div>` : ""}
    ${l.t === "b" ? `<div class="bullet-controls"><label><input type="checkbox" data-include ${l.off ? "" : "checked"}> Include in PDF</label>
      ${choices ? '<button data-act="wording">Choose wording</button>' : ""}${projectAssignment(section,li)}</div>` : ""}
    <div class="chips"></div></div>`;
}
function selectionStats() {
  let total = 0, on = 0; const repeats = [];
  for (const section of S.doc.sections) {
    const seen = new Set();
    for (const line of section.lines) {
      if (isHeading(line)) seen.clear();
      if (line.t !== "b") continue;
      total++;
      if (line.off) continue;
      on++;
      const key = bulletKey(line.x);
      if (key && seen.has(key)) repeats.push(line);
      seen.add(key);
    }
  }
  return {total, on, repeats};
}
function updateSelectionBar() {
  const {total, on, repeats} = selectionStats();
  $("#bulletCount").textContent = `${on} of ${total} bullets included`;
  const btn = $("#hideRepeats"); btn.hidden = !repeats.length;
  btn.textContent = `Hide ${repeats.length} repeated ${repeats.length === 1 ? "bullet" : "bullets"}`;
}
const contactUnescape = (s) => s.replace(/\\([\\|[\]()])/g, "$1");
function contactHref(value) {
  if (!value || /[\s<>"\\\x00-\x1f\x7f]/.test(value)) return "";
  if (/^(?:mailto:[\w.+-]+@[\w-]+(?:\.[\w-]+)+|tel:\+?\d[\d().-]*)$/i.test(value)) return value;
  if (/^https?:\/\/[^/?#@]+(?:[/?#]|$)/i.test(value)) {
    try { const u = new URL(value); if (u.hostname && !u.username && !u.password && u.port !== "0") return value; } catch { /* Not a valid destination. */ }
  }
  return "";
}
function bareContactParts(text) {
  const parts = []; let pos = 0;
  for (const m of text.matchAll(/(?:mailto:)?[\w.+-]+@[\w-]+\.[\w.-]+|https?:\/\/[^\s|<>]+|(?:[\w-]+\.)?(?:linkedin|github)\.com\/[^\s|<>]+/gi)) {
    const token = m[0].replace(/[.,;:)]+$/, ""), email = !token.includes("/") && token.includes("@");
    const href = contactHref(email ? "mailto:" + token.replace(/^mailto:/i, "") : /^https?:\/\//i.test(token) ? token : "https://" + token);
    if (!href) continue;
    let label = email ? token.replace(/^mailto:/i, "") : token;
    if (!email) { const u = new URL(href); if (/(^|\.)linkedin\.com$/i.test(u.hostname)) label = "linkedin.com" + u.pathname.replace(/\/+$/, ""); }
    if (m.index > pos) parts.push({label:text.slice(pos, m.index)});
    parts.push({label, href}); pos = m.index + token.length;
  }
  if (pos < text.length) parts.push({label:text.slice(pos)});
  return parts;
}
function contactEntries(line) {
  return (line.match(/(?:\\.|[^\\|]|\\$)+/g) || []).map((r) => r.trim()).filter(Boolean).map((raw) => {
    const m = /^\[((?:\\.|[^\]\\])*)\]\((.*)\)$/.exec(raw);
    if (m) {
      const label = contactUnescape(m[1]), url = contactUnescape(m[2]);
      return {raw, label, url, parts:[{label, href:contactHref(url)}]};
    }
    const text = contactUnescape(raw), parts = bareContactParts(text);
    return {raw, label:parts.length === 1 ? parts[0].label : text, url:parts.length === 1 ? parts[0].href || "" : "", parts};
  });
}
function contactFields(line) {
  const entries = contactEntries(line);
  return `<div class="contact-heading"><h3 id="contactTitle">Contact details</h3><button data-act="contact-add">+ Add contact</button></div>
    <p class="muted small">These entries print in order. Each can have its own link.</p>
    <ul id="contactLinks">${entries.map((item, i) => `<li><span>${item.parts.map(({label, href}) => href
      ? `<a href="${esc(href)}" title="${esc(href)}"${/^https?:/i.test(href) ? ' target="_blank" rel="noopener noreferrer"' : ""}>${esc(label)}</a>`
      : esc(label)).join("")}</span><button class="ghost" data-act="contact-edit" data-i="${i}" aria-label="Edit contact ${i+1}: ${esc(item.label)}">Edit</button></li>`).join("")}</ul>
    ${entries.length ? "" : '<p class="muted small">No contact details will print.</p>'}`;
}
function replaceContactLine(md, contact) {
  // An edit to the header must not reformat the owner's Markdown body.
  const eol = md.includes("\r\n") ? "\r\n" : "\n", lines = md.split(eol), headers = [];
  for (let i=0; i<lines.length && headers.length<3 && !lines[i].startsWith("## "); i++) {
    if (lines[i].trim() && !lines[i].startsWith("#")) headers.push(i);
  }
  if (headers.length === 3) lines.splice(headers[2], 1, ...(contact ? [contact] : []));
  else if (contact) lines.splice((headers.at(-1) ?? -1) + 1, 0, contact);
  return lines.join(eol);
}
function editContact(index) {
  const items = contactEntries(S.doc.contact), item = items[index];
  openModal(item ? "Edit contact" : "Add contact", `<form id="contactForm">
    <label>Display text<input id="contactLabel" type="text" required placeholder="e.g. Portfolio" value="${esc(item?.label || "")}"></label>
    <label>Link (optional)<input id="contactUrl" type="text" inputmode="url" autocomplete="off" autocapitalize="none" spellcheck="false"
      placeholder="https://example.com" aria-describedby="contactHint contactError" value="${esc(item?.url || "")}"></label>
    <p id="contactHint" class="small muted">Use a web address, an email address or a tel: link. Leave blank to print plain text.</p>
    <p id="contactError" class="small" role="alert" hidden></p>
    <div class="contact-actions">${item ? '<button type="button" class="ghost" id="contactRemove">Remove contact</button>' : ""}
    <button type="button" id="contactCancel">Cancel</button><button type="submit" class="primary">${item ? "Save contact" : "Add to header"}</button></div></form>`);
  const labelField = $("#contactLabel"), urlField = $("#contactUrl"), error = $("#contactError");
  function commit(raw) {
    const md = currentMd();
    pushUndo();
    if (raw === null) items.splice(index, 1);
    else if (item) items[index] = {raw};
    else items.push({raw});
    S.doc.contact = items.map((c) => c.raw).join(" | ");
    closeModal(); $("#contactSection").innerHTML = contactFields(S.doc.contact);
    changed(replaceContactLine(md, S.doc.contact));
    const idx = item ? Math.min(index, items.length-1) : items.length-1;
    ($(`[data-act="contact-edit"][data-i="${idx}"]`) || $('[data-act="contact-add"]')).focus();
    if (raw === null) toast("Contact removed. Undo restores it.");
  }
  $("#contactCancel").onclick = closeModal;
  if (item) $("#contactRemove").onclick = () => commit(null);
  $("#contactForm").oninput = (e) => { e.target.removeAttribute("aria-invalid"); error.hidden = true; };
  $("#contactForm").onsubmit = (e) => {
    e.preventDefault();
    const label = labelField.value.trim(); let url = urlField.value.trim();
    if (/^[\w.+-]+@[\w-]+(?:\.[\w-]+)+$/.test(url)) url = "mailto:" + url;
    else if (/^(?:[\w-]+\.)+[a-z]{2,}(?=[:/?#]|$)/i.test(url)) url = "https://" + url;
    if (!label || (url && !contactHref(url))) {
      const field = label ? urlField : labelField;
      error.textContent = label ? "Enter a complete web address, email address or tel: number." : "Enter the text to print.";
      error.hidden = false; field.setAttribute("aria-invalid", "true"); field.focus(); return;
    }
    if (item && label === item.label && url === item.url) { closeModal(); return; }
    const text = label.replace(/[\\|[\]]/g, "\\$&");
    const needsWrapper = url || /^(?:#|<!--)/.test(label) || bareContactParts(label).some((p) => p.href);
    commit(needsWrapper ? `[${text}](${url.replace(/[()|]/g, "\\$&")})` : text);
  };
  labelField.focus();
}
function interestFields(section) {
  return `<div class="interest-grid">${section.lines.map((l, i) => `<div class="interest-item${l.off ? " left-out" : ""}">
    ${l.t === "b" ? `<input type="checkbox" data-interest-on="${i}" aria-label="Include interest ${i+1} in PDF"${l.off ? "" : " checked"}>` : ""}
    <input type="text" data-interest="${i}" aria-label="Interest ${i+1}" value="${esc(l.x)}" placeholder="Interest" autocomplete="off">
    <button data-act="interest-remove" data-i="${i}" aria-label="Remove interest ${i+1}">×</button></div>`).join("")}</div>
    <button data-act="interest-add" aria-label="Add interest to ${esc(section.name)}">+ Add interest</button>
    <span class="muted small">Keep phrases like Table Tennis together.</span>`;
}
function renderEditor() {
  const root = $("#structEd"); const sc = root.scrollTop; const d = S.doc;
  let h = `<div class="bullet-summary"><strong id="bulletCount"></strong><p>Uncheck a bullet to leave it out of this draft's PDF. Its wording stays here.</p>
    <button id="hideRepeats" data-act="hide-repeats" hidden></button></div><div class="hdr-card">
    <label>Name<input class="hdr-in" data-f="name" type="text" value="${esc(d.name)}"></label>
    <label>Title line<input class="hdr-in" data-f="title" type="text" value="${esc(d.title)}"></label>
    <section id="contactSection" aria-labelledby="contactTitle">${contactFields(d.contact)}</section></div>`;
  d.sections.forEach((s, si) => {
    h += `<div class="sec" data-si="${si}"><div class="sec-head"><input class="secname" data-si="${si}" type="text" value="${esc(s.name)}" aria-label="Section name">
      <span class="tools"><button data-act="sup" aria-label="Move section up">↑</button><button data-act="sdown" aria-label="Move section down">↓</button><button data-act="sdel" aria-label="Delete section">✕</button></span></div>`;
    if (interestList(s)) { h += interestFields(s) + "</div>"; return; }
    s.lines.forEach((l, li) => { h += lineHtml(l, si, li); });
    h += `<div class="tools"><button data-act="sadd-b">+ bullet</button> <button data-act="sadd-h">+ heading</button> <button data-act="sadd-p">+ text line</button></div></div>`;
  });
  h += `<button data-act="addsec">+ Add section</button>` + (d.sections.some((s) => interestTitle(s.name)) ? "" : ' <button data-act="interests-section">+ Add interests</button>');
  root.innerHTML = h;
  $$("#structEd textarea").forEach(autosize);
  requestAnimationFrame(() => { $$("#structEd textarea").forEach(autosize); root.scrollTop = sc; });
  root.scrollTop = sc; updateJobSel(); refreshChips(); updateSelectionBar();
}
window.addEventListener("resize", () => $$("#structEd textarea").forEach(autosize));
function autosize(ta) { ta.style.height = "auto"; ta.style.height = ta.scrollHeight + 2 + "px"; }

function pushUndo() { S.undo.push(currentMd()); if (S.undo.length > 60) S.undo.shift(); $("#undoBtn").disabled = false; }
function undo() {
  if (!S.undo.length) return;
  const md = S.undo.pop(); S.doc = parseMd(md); $("#undoBtn").disabled = !S.undo.length;
  if (S.mode === "md") $("#mdArea").value = md;
  renderEditor(); changed(md);
}
function changed(exactMd = null) {
  S.exactMd = exactMd;
  S.dirty = true; $("#saveState").textContent = "Unsaved changes";
  S.previewed = ""; $("#openPdf").hidden = true; $("#exportLink").hidden = true; setPv("Text changed · preview out of date");
  $("#buildIssue").hidden = true;
  if (S.mode === "struct" && $("#bulletCount")) updateSelectionBar();
  clearTimeout(S.saveT); S.saveT = setTimeout(save, 900);
  if ($("#autoRender").checked && S.view === "workshop") { clearTimeout(S.renderT); S.renderT = setTimeout(() => doRender(false), 1600); }
}
let saving = null;
async function save() {
  clearTimeout(S.saveT);
  while (saving) { if (!await saving) return false; }
  if (!S.name || !S.doc || !S.dirty) return true;
  const name = S.name, md = currentMd(), revision = S.revision;
  saving = (async () => {
    try {
      const r = await api("/api/draft", { name, md, revision });
      if (S.name === name) {
        S.dirty = currentMd() !== md; S.savedMd = md; S.revision = r.revision;
        $("#saveState").textContent = S.dirty ? "Unsaved changes" : "Saved locally";
      }
      return true;
    } catch (e) { $("#saveState").textContent = e.message; toast("Draft not saved: " + e.message, true); return false; }
    finally { saving = null; }
  })();
  return await saving && (!S.dirty || save());
}

function secIndex(key) { return S.doc.sections.findIndex((s) => s.name.toLowerCase().includes(key)); }
function ensureSection(key, name, atIndex) {
  let i = secIndex(key);
  if (i < 0) { const sec = { name, lines: [] }; if (atIndex === undefined || atIndex > S.doc.sections.length) S.doc.sections.push(sec); else S.doc.sections.splice(atIndex, 0, sec); i = secIndex(key); }
  return i;
}
function updateJobSel() {
  const sel = $("#jobSel"), prev = sel.selectedOptions[0]?.heading; sel.replaceChildren();
  const i = S.doc.sections.findIndex(isExperience); if (i < 0) { sel.innerHTML = '<option value="-1">(no experience section yet)</option>'; return; }
  let role = "";
  S.doc.sections[i].lines.forEach((l, li) => {
    if (!isHeading(l)) return;
    if (l.t === "h3") role = plainInline(l.x).split(" (")[0];
    const label = l.t === "h3" ? role : `${role} / ${plainInline(l.x).split(" | ")[0]}`;
    const o = new Option(label, li); o.heading = l; sel.add(o); if (l === prev) o.selected = true;
  });
  if (!sel.options.length) sel.innerHTML = '<option value="-1">(end of Experience)</option>';
}
function addBullet(text) {
  const si0 = S.doc.sections.findIndex(isExperience), existing = S.doc.sections[si0]?.lines || [];
  const first = Math.max(0, parseInt($("#jobSel").value, 10) + 1 || 0);
  const at = groupEnd(existing, first-1);
  const same = existing.slice(first, at).find((l) => l.t === "b" && bulletKey(l.x) === bulletKey(text));
  if (same) { toast(same.off ? "Already in this role. Check Include in PDF to restore it." : "This bullet is already included for this role."); return; }
  pushUndo(); const si = si0 >= 0 ? si0 : ensureSection("experience", "Professional Experience", 2); const lines = S.doc.sections[si].lines;
  lines.splice(at, 0, { t: "b", x: text }); afterStructChange(si, at); toast("Bullet added to this draft.");
}
function addToSection(key, name, kind, text) {
  pushUndo(); const si = ensureSection(key, name); const lines = S.doc.sections[si].lines;
  lines.push({ t: kind, x: text }); expandInterests(S.doc.sections[si]); afterStructChange(si, lines.length - 1);
}
function setSummary(text) {
  pushUndo(); const si = ensureSection("summary", "Summary", 0); S.doc.sections[si].lines = [{ t: "p", x: text }]; afterStructChange(si, 0);
}
function replaceSkills(lines) {
  pushUndo(); const si = ensureSection("skill", "Technical Skills", Math.min(1, S.doc.sections.length));
  S.doc.sections[si].lines = lines.map((x) => ({ t: "p", x })); afterStructChange(si, 0);
}
function appendRows(lines) {
  pushUndo(); const si = ensureSection("skill", "Technical Skills", Math.min(1, S.doc.sections.length));
  lines.forEach((x) => S.doc.sections[si].lines.push({ t: "p", x })); afterStructChange(si, S.doc.sections[si].lines.length - 1);
}
function afterStructChange(si, li) {
  if (S.mode === "md") $("#mdArea").value = toMd(S.doc);
  renderEditor(); changed();
  const el = $(`#structEd .ln[data-si="${si}"][data-li="${li}"]`);
  if (el) el.scrollIntoView({ block: "nearest" });
}
function chooseWording(si, li) {
  const section = S.doc.sections[si], line = section.lines[li];
  const heading = section.lines.slice(0, li).reverse().find((l) => l.t === "h3")?.x || "";
  const groups = Review.bulletOptions(section.name, heading);
  if (!groups.length) { toast("No review wording is available for this role or project. You can edit the line directly, or confirm a project in Review wording."); return; }
  const original = bulletKey(line.x), start = Math.max(0, groups.findIndex((g) => g.options.some((o) => bulletKey(o.text) === original)));
  openModal("Choose wording", `<p class="muted">Replace just this bullet in <strong>${esc(S.name)}</strong>. Your Review wording decisions stay the same.</p>
    <label class="wording-topic">Bullet topic<select id="wordingTopic">${groups.map((g,i) => `<option value="${i}"${i === start ? " selected" : ""}>${esc(g.title)}</option>`).join("")}</select></label>
    <div id="wordingOptions"></div>`, (event) => {
    const b = event.target.closest("button[data-wording]"); if (!b) return;
    const text = groups[+$("#wordingTopic").value].options[+b.dataset.wording].text;
    pushUndo(); line.x = text; closeModal(); afterStructChange(si, li);
    $(`.ln[data-si="${si}"][data-li="${li}"] [data-act="wording"]`).focus();
    toast(line.off ? "Wording changed. This bullet is still left out." : "Wording replaced in this draft.");
  });
  const fill = () => {
    $("#wordingOptions").innerHTML = groups[+$("#wordingTopic").value].options.map((o,i) => {
      const current = bulletKey(o.text) === original;
      return `<article class="card"><strong>${esc(o.label)}</strong><p>${boldHtml(o.text)}</p><button data-wording="${i}"${current ? " disabled" : ""}>${current ? "Current wording" : "Use this wording"}</button></article>`;
    }).join("");
  };
  $("#wordingTopic").onchange = fill; fill(); $("#wordingTopic").focus();
}
function insertAtCursor(text) {
  const ta = S.lastFocus;
  if (!ta || !ta.isConnected) { toast("Click into a line in the editor first, then insert."); return; }
  const v = ta.value; let ins = text;
  if (ta.selectionStart === ta.selectionEnd && v.trim() && !/[,:(]\s*$/.test(v.slice(0, ta.selectionStart)) && ta.selectionStart === v.length) ins = ", " + text;
  ta.setRangeText(ins, ta.selectionStart, ta.selectionEnd, "end"); ta.dispatchEvent(new Event("input", { bubbles: true })); ta.focus();
}

function initEditorEvents() {
  const root = $("#structEd");
  function focusInterest(si, idx) {
    const sec = $(`.sec[data-si="${si}"]`, root);
    ($(`[data-interest="${idx}"]`, sec) || $('[data-act="interest-add"]', sec)).focus();
  }
  function addInterest(si, at) {
    const lines = S.doc.sections[si].lines;
    if (at > 0 && !lines[at-1].x.trim()) { focusInterest(si, at-1); return; }
    pushUndo(); lines.splice(at, 0, {t:lines[at-1]?.t || "p", x:""}); renderEditor(); focusInterest(si, at);
  }
  root.addEventListener("change", (e) => {
    if (e.target.matches("[data-project-to]")) {
      const row = e.target.closest(".ln"), si = +row.dataset.si, li = +row.dataset.li, lines = S.doc.sections[si].lines;
      const dest = lines[+e.target.value];
      if (!dest || parentHeading(lines, +e.target.value, true) !== parentHeading(lines, li, true)) return;
      pushUndo(); const [bullet] = lines.splice(li,1), at = groupEnd(lines, lines.indexOf(dest));
      lines.splice(at,0,bullet); afterStructChange(si,at);
      $(`.ln[data-si="${si}"][data-li="${at}"] [data-project-to]`, root)?.focus(); return;
    }
    if (e.target.matches("[data-interest-on]")) {
      const si = +e.target.closest(".sec").dataset.si;
      pushUndo(); S.doc.sections[si].lines[+e.target.dataset.interestOn].off = !e.target.checked;
      e.target.closest(".interest-item").classList.toggle("left-out", !e.target.checked); changed(); return;
    }
    if (e.target.matches(".secname")) {
      const sec = e.target.closest(".sec"), s = S.doc.sections[+sec.dataset.si];
      if (!!$(".interest-grid", sec) !== interestList(s)) { expandInterests(s); renderEditor(); }
      return;
    }
    if (!e.target.matches("[data-include]")) return;
    const row = e.target.closest(".ln"), si = +row.dataset.si, li = +row.dataset.li;
    pushUndo(); S.doc.sections[si].lines[li].off = !e.target.checked;
    row.classList.toggle("left-out", !e.target.checked); refreshChips(); changed();
  });
  root.addEventListener("focusin", (e) => { if (e.target.matches(".ln textarea")) S.lastFocus = e.target; });
  root.addEventListener("input", (e) => {
    const t = e.target;
    if (t.matches(".hdr-in")) { S.doc[t.dataset.f] = t.value; changed(); return; }
    if (t.matches("[data-interest]")) {
      const si = +t.closest(".sec").dataset.si, idx = +t.dataset.interest, line = S.doc.sections[si].lines[idx];
      const parts = line.t === "p" ? interestParts(t.value) : [t.value];
      if (parts.length === 1) S.doc.sections[si].lines[idx].x = t.value;
      else {
        pushUndo(); S.doc.sections[si].lines.splice(idx, 1, ...parts.map((x) => ({t:"p", x})));
        renderEditor(); focusInterest(si, idx + parts.length - 1);
      }
      changed(); return;
    }
    if (t.matches(".secname")) { S.doc.sections[+t.dataset.si].name = t.value; changed(); updateJobSel(); return; }
    if (t.matches(".ln textarea")) {
      const v = t.value.replace(/\s*\n+\s*/g, " "); if (v !== t.value) t.value = v;
      S.doc.sections[+t.dataset.si].lines[+t.dataset.li].x = v; autosize(t); refreshChips(); changed();
      if (isHeading(S.doc.sections[+t.dataset.si].lines[+t.dataset.li])) {
        updateJobSel();
        $$(`select[data-project-to] option[value="${+t.dataset.li}"]`, t.closest(".sec")).forEach((o) => {
          if (t.closest(".ln").classList.contains("h4")) o.textContent = v.split(" | ")[0] || "Untitled project";
        });
      }
    }
  });
  root.addEventListener("keydown", (e) => {
    if (e.target.matches("[data-interest]") && e.key === "Enter" && !e.isComposing && !e.ctrlKey && !e.metaKey) {
      e.preventDefault(); addInterest(+e.target.closest(".sec").dataset.si, +e.target.dataset.interest + 1); return;
    }
    if (e.target.matches(".ln textarea") && formatShortcut(e, true)) return;
    if (e.target.matches(".ln textarea") && e.key === "Enter" && !e.shiftKey && !e.ctrlKey) {
      e.preventDefault(); const si = +e.target.dataset.si, li = +e.target.dataset.li; const cur = S.doc.sections[si].lines[li];
      pushUndo(); S.doc.sections[si].lines.splice(li + 1, 0, { t: isHeading(cur) ? "b" : cur.t, x: "" }); renderEditor(); changed();
      const nt = $(`#structEd textarea[data-si="${si}"][data-li="${li + 1}"]`); if (nt) nt.focus();
    }
  });
  root.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-act]"); if (!b) return; const act = b.dataset.act;
    const ln = b.closest(".ln"); const sec = b.closest(".sec"); const si = sec ? +sec.dataset.si : -1;
    const move = (arr, i, d) => { const j = i + d; if (j < 0 || j >= arr.length) return false; [arr[i], arr[j]] = [arr[j], arr[i]]; return true; };
    if (act === "contact-add" || act === "contact-edit") { editContact(act === "contact-add" ? -1 : +b.dataset.i); return; }
    if (act === "hide-repeats") {
      const {repeats} = selectionStats(); if (!repeats.length) return;
      pushUndo(); repeats.forEach((l) => { l.off = true; }); renderEditor(); changed(); $("#undoBtn").focus();
      toast("Repeated bullets hidden. The first copy in each role or project stays included."); return;
    }
    if (act === "addsec") { pushUndo(); S.doc.sections.push({ name: "New section", lines: [] }); renderEditor(); changed(); return; }
    if (act === "interests-section") {
      pushUndo(); S.doc.sections.push({name:"Interests", lines:[{t:"p", x:""}]}); renderEditor(); focusInterest(S.doc.sections.length-1, 0); return;
    }
    if (ln) {
      const li = +ln.dataset.li; const lines = S.doc.sections[si].lines;
      if (act === "bold" || act === "italic") { toggleEmphasis($("textarea", ln), act === "bold" ? 2 : 1, true); return; }
      if (act === "wording") { chooseWording(si, li); return; }
      const heading = lines[li].t, role = heading === "h3", work = isExperience(S.doc.sections[si]);
      if (act === "new-project" || act === "project-bullet") {
        pushUndo(); const project = act === "new-project", at = groupEnd(lines, li, project);
        lines.splice(at, 0, project ? {t:"h4", x:"New project"} : {t:"b", x:""});
        afterStructChange(si, at); const ta = $(`.ln[data-si="${si}"][data-li="${at}"] textarea`, root);
        ta.focus(); ta.select(); return;
      }
      if (work && isHeading(lines[li]) && ["up","down","dup","del"].includes(act)) {
        const end = groupEnd(lines, li, role), count = end-li;
        if (act === "dup") {
          pushUndo(); lines.splice(end,0,...lines.slice(li,end).map((l) => ({...l})));
        } else if (act === "del") {
          if (count > 1 && !confirm(role ? "Remove this role and its contents from the draft? Undo restores them." : "Remove the project heading and keep its contents directly under the role?")) return;
          pushUndo(); const parent = parentHeading(lines,li-1,true), block = lines.splice(li,count);
          if (!role) lines.splice(groupEnd(lines,parent),0,...block.slice(1));
        } else {
          const sibling = act === "up" ? parentHeading(lines,li-1,role) : end;
          if (sibling < 0 || lines[sibling]?.t !== heading) return;
          pushUndo();
          const at = act === "up" ? sibling : groupEnd(lines,sibling,role)-count;
          const block = lines.splice(li,count); lines.splice(at,0,...block);
        }
        renderEditor(); changed(); return;
      }
      if (act === "ty") { if (lines[li].off) { toast("Include this bullet before changing its line type."); return; } pushUndo(); lines[li].t = NEXT_TY[lines[li].t]; }
      else if (act === "up" || act === "down") {
        const dir = act === "up" ? -1 : 1, neighbor = lines[li+dir];
        if (!neighbor || (work && isHeading(neighbor))) return;
        pushUndo(); move(lines, li, dir);
      }
      else if (act === "dup") { pushUndo(); lines.splice(li + 1, 0, { ...lines[li] }); }
      else if (act === "del") { pushUndo(); lines.splice(li, 1); }
      renderEditor(); changed(); return;
    }
    if (sec) {
      if (act === "interest-add") { addInterest(si, S.doc.sections[si].lines.length); return; }
      if (act === "interest-remove") {
        const idx = +b.dataset.i, lines = S.doc.sections[si].lines;
        pushUndo(); lines.splice(idx, 1); renderEditor(); changed(); focusInterest(si, Math.min(idx, lines.length-1)); return;
      }
      if (act === "sup") { pushUndo(); if (!move(S.doc.sections, si, -1)) return; }
      else if (act === "sdown") { pushUndo(); if (!move(S.doc.sections, si, 1)) return; }
      else if (act === "sdel") { if (!confirm("Delete the whole section?")) return; pushUndo(); S.doc.sections.splice(si, 1); }
      else if (act.startsWith("sadd")) { pushUndo(); S.doc.sections[si].lines.push({ t: act === "sadd-b" ? "b" : act === "sadd-h" ? "h3" : "p", x: "" }); renderEditor(); changed(); const lastI = S.doc.sections[si].lines.length - 1; const nt = $(`#structEd textarea[data-si="${si}"][data-li="${lastI}"]`); if (nt) nt.focus(); return; }
      renderEditor(); changed();
    }
  });
  $("#mdArea").addEventListener("input", () => { S.doc = parseMd($("#mdArea").value); updateJobSel(); changed(); });
  $("#mdArea").addEventListener("keydown", (e) => formatShortcut(e,true));
}

function setMode(m) {
  if (m === S.mode || !S.doc) return;
  if (m === "md") { $("#mdArea").value = currentMd(); } else { S.exactMd = $("#mdArea").value; S.doc = parseMd(S.exactMd); }
  S.mode = m; $("#modeStruct").classList.toggle("on", m === "struct"); $("#modeMd").classList.toggle("on", m === "md");
  $("#structEd").hidden = m === "md"; $("#mdEd").hidden = m !== "md";
  if (m === "struct") renderEditor();
}

/* ---------------------------------------------------------------- drafts */
async function loadDraftList(select) {
  const list = await api("/api/drafts"); const sel = $("#draftSel"); sel.innerHTML = "";
  list.forEach((d) => { const o = document.createElement("option"); o.value = d.name; o.textContent = d.name; sel.appendChild(o); });
  if (select && list.some((d) => d.name === select)) sel.value = select;
  const gallery = $("#galleryDraft"); gallery.replaceChildren(...Array.from(sel.options, (o) => o.cloneNode(true))); gallery.value = sel.value;
  return list;
}
async function openDraft(name) {
  const opening = ++S.opening;
  const r = await api("/api/draft?name=" + encodeURIComponent(name));
  if (opening !== S.opening) return;
  clearTimeout(S.renderT); S.savedMd = r.md; S.revision = r.revision; S.template = r.template; S.previewed = "";
  S.missingTemplate = r.missing_template || "";
  if (S.missingTemplate) toast("The saved custom layout is unavailable on this machine. Showing Original; choose a layout to replace it.");
  S.name = r.name; S.doc = parseMd(r.md); S.undo = []; $("#undoBtn").disabled = true; S.drift = [];
  S.typography = r.typography || {}; syncPrintSettings();
  lsSet("rw-draft", name); $("#draftSel").value = name; $("#galleryDraft").value = name;
  if (S.mode === "md") $("#mdArea").value = r.md; else renderEditor();
  $("#saveState").textContent = "Loaded " + name; S.dirty = false;
  resetPreview(); renderBank(); Studio.context(); if (S.view === "workshop") doRender(false);
}
async function newDraft(kind) {
  if (kind === "dup" && !S.doc) return;
  if (kind !== "dup" && S.dirty && !await save()) return;
  const name = (prompt(kind === "dup" ? "Name for the copy:" : "Name for the new blank draft:", kind === "dup" ? S.name + "-copy" : "my-draft") || "").trim();
  if (!name) return;
  let md;
  if (kind === "dup") md = currentMd();
  else {
    const d = S.doc || { name: "Your name", title: "Role title", contact: "Contact details", sections: [] }; const exp = d.sections.find((s) => /experience/i.test(s.name)); const job = exp && exp.lines.find((l) => l.t === "h3"); const edu = d.sections.find((s) => /education/i.test(s.name)); const school = edu && edu.lines.find((l) => l.t === "h3");
    md = toMd({ name: d.name, title: d.title, contact: d.contact, sections: [
      { name: "Summary", lines: [{ t: "p", x: "" }] }, { name: "Technical Skills", lines: [{ t: "p", x: "Languages: " }] },
      { name: "Professional Experience", lines: [job ? { t: "h3", x: job.x } : { t: "h3", x: "Software Developer, Company (Month Year – Present | City)" }, { t: "b", x: "" }] },
      { name: "Projects", lines: [{ t: "b", x: "" }] }, { name: "Education", lines: [school ? { t: "h3", x: school.x } : { t: "h3", x: "Degree, School (Year – Year)" }] }] });
  }
  try { await api("/api/draft", { name, md, revision: "", template: kind === "dup" ? S.template : undefined,
    typography: kind === "dup" ? S.typography : undefined }); await loadDraftList(name); await openDraft(name); toast("Created " + name); }
  catch (e) { toast(e.message, true); }
}
async function deleteDraft() {
  if (!S.doc) return;
  if (!confirm(`Delete draft "${S.name}"? It moves to a trash folder, it is not erased.`)) return;
  if (S.dirty && !await save()) return;
  try { await api("/api/draft/delete", { name: S.name }); const list = await loadDraftList(); if (list.length) await openDraft(list[0].name); else emptyEditor(); }
  catch (e) { toast(e.message, true); }
}
async function showHistory() {
  if (!S.doc) return;
  const items = await api("/api/history?name=" + encodeURIComponent(S.name));
  const body = items.length ? items.map((h) => `<div class="card"><div class="meta"><strong>${esc(h.id.replace(/^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)$/, "$1-$2-$3 $4:$5:$6"))}</strong></div><div class="acts"><button data-h="${esc(h.id)}">Restore into the editor</button></div></div>`).join("") : "<p class='muted'>No earlier versions yet. A snapshot is kept when you save over changed text.</p>";
  openModal("History of " + S.name, body + "<p class='muted small'>Restoring does not save by itself; use Undo to step back.</p>", async (ev) => {
    const b = ev.target.closest("button[data-h]"); if (!b) return;
    const r = await api(`/api/history?name=${encodeURIComponent(S.name)}&id=${encodeURIComponent(b.dataset.h)}`);
    pushUndo(); S.doc = parseMd(r.md); if (S.mode === "md") $("#mdArea").value = toMd(S.doc); else renderEditor(); changed(); closeModal(); toast("Restored. Undo goes back.");
  });
}

/* ---------------------------------------------------------------- render + preview */
const printFields = {body_pt:"typeSize", margin_mm:"typeMargin", line_height:"typeLeading"};
function syncPrintSettings() {
  for (const [k, id] of Object.entries(printFields)) $("#" + id).value = S.typography[k] ?? "";
  $("#typeBalance").checked = S.typography.balance !== false; $("#typeToggle").disabled = !S.doc;
  $("#typePanel").hidden = true; $("#typeToggle").setAttribute("aria-expanded", "false");
  $("#typeStatus").textContent = "";
}
function initPrintSettings() {
  const form = $("#typePanel"), fields = $("#typeFields");
  $("#typeToggle").onclick = () => {
    form.hidden = !form.hidden; $("#typeToggle").setAttribute("aria-expanded", String(!form.hidden));
    if (!form.hidden) $("#typeSize").focus();
  };
  form.oninput = () => { $("#typeStatus").textContent = "Not applied yet."; };
  async function apply(options) {
    if (!S.doc || S.typeBusy) return;
    const name = S.name, opening = S.opening;
    fields.disabled = S.typeBusy = true; $("#exportBtn").disabled = true; $("#typeStatus").textContent = "Saving…";
    let updated = false;
    try {
      const r = await api("/api/draft/typography", {name, typography: options, previous: S.typography});
      if (name !== S.name || opening !== S.opening) return;
      S.typography = r.typography;
      for (const [k, id] of Object.entries(printFields)) $("#" + id).value = S.typography[k] ?? "";
      $("#typeBalance").checked = S.typography.balance !== false;
      resetPreview(); $("#typeStatus").textContent = "Saved for " + name + "."; updated = true;
    } catch (e) { if (name === S.name) $("#typeStatus").textContent = e.message; }
    finally { fields.disabled = S.typeBusy = false; $("#exportBtn").disabled = S.exporting; }
    if (updated && S.view === "workshop") { clearTimeout(S.renderT); doRender(false); }
  }
  form.onsubmit = (e) => {
    e.preventDefault(); const options = {};
    for (const [k, id] of Object.entries(printFields)) { const el = $("#" + id); if (el.value !== "") options[k] = el.valueAsNumber; }
    if (!$("#typeBalance").checked) options.balance = false;
    apply(options);
  };
  $("#typeReset").onclick = () => apply({});
}
function setPv(msg) { $("#pvStats").innerHTML = chip(msg, "muted"); }
function resetPreview() {
  S.previewed = ""; $("#pdf").removeAttribute("src"); $("#openPdf").hidden = true; $("#exportLink").hidden = true;
  $("#buildIssue").hidden = true; $("#pvChecks").replaceChildren(); setPv("No current preview");
}
function emptyEditor() {
  S.doc = null; S.name = ""; S.dirty = false; S.template = "original"; S.typography = {}; syncPrintSettings(); S.missingTemplate = ""; S.savedMd = ""; S.undo = [];
  $("#undoBtn").disabled = true; $("#saveState").textContent = ""; $("#mdArea").value = "";
  $("#structEd").innerHTML = "<p class='empty-state'>No drafts yet. Use Manage draft → New draft to start.</p>";
  $("#bankBody").replaceChildren(); resetPreview(); Studio.context();
}
async function doRender(exportIt) {
  if (!S.doc || (exportIt && (S.exporting || S.typeBusy))) return;
  if (!exportIt && S.rendering) { S.renderAgain = true; return; }
  if (exportIt) { S.exporting = true; $("#exportBtn").disabled = true; }
  else S.rendering = true;
  const md = currentMd(), name = S.name, template = S.template, typography = S.typography;
  const stillCurrent = () => S.doc && name === S.name && template === S.template && typography === S.typography && md === currentMd();
  setPv(exportIt ? "Exporting PDF…" : "Building preview…");
  try {
    if (exportIt && !await save()) { if (stillCurrent()) setPv("Export stopped · draft not saved"); return; }
    const r = await api("/api/render", { md, template, typography, export: exportIt ? name : "" });
    if (stillCurrent()) {
      showRender(r);
      if (r.export) { const a = $("#exportLink"); a.href = r.export.url; a.hidden = false; }
    }
    if (exportIt) toast(r.export ? "Exported to " + r.export.path : "Export stopped: " + (r.error || "Build failed"), !r.export);
  } catch (e) { if (stillCurrent()) showRender({ok: false, error: e.message}); }
  finally {
    if (exportIt) { S.exporting = false; $("#exportBtn").disabled = S.typeBusy; }
    else { S.rendering = false; if (S.renderAgain) { S.renderAgain = false; if (S.view === "workshop") doRender(false); } }
  }
}
function showRender(r) {
  if (!r.ok) {
    resetPreview(); $("#pvStats").innerHTML = chip("PDF unavailable", "bad");
    $("#buildReason").textContent = r.error || "Build failed."; $("#buildIssue").hidden = false;
    const skill = (r.blocking_skills || [])[0], si = secIndex("skill");
    const li = skill && si >= 0 ? S.doc.sections[si].lines.findIndex((l) => !l.off && l.x.toLowerCase().includes(skill.toLowerCase())) : -1;
    const edit = $("#editBlockedSkill"); edit.hidden = li < 0;
    edit.onclick = () => {
      setMode("struct"); Studio.pane("editor"); const ta = $(`#structEd textarea[data-si="${si}"][data-li="${li}"]`);
      if (!ta) return;
      const start = ta.value.toLowerCase().indexOf(skill.toLowerCase()); ta.focus(); ta.setSelectionRange(start, start + skill.length);
    };
    return;
  }
  $("#buildIssue").hidden = true;
  S.previewed = S.template;
  const p = r.pdf || {}; const c = r.checks || {}; S.drift = c.drift || [];
  const chips = [];
  chips.push(chip(p.pages === 1 ? "1 page" : (p.pages || "?") + " pages", p.pages === 1 ? "good" : "bad", "Resumes for 0 to 5 years should be one page"));
  if (p.height && p.bottom) chips.push(chip(Math.round((p.height - p.bottom) * 25.4 / 72) + " mm below final line", "", "Includes the bottom margin; this is not all available for more text."));
  chips.push(chip((c.untraceable || []).length + " numbers not in master", (c.untraceable || []).length ? "bad" : "good"));
  chips.push(chip((c.truthfulness || []).length + " skills to check", (c.truthfulness || []).length ? "warn" : "good"));
  chips.push(chip((c.drift || []).length + " drift notes", "", "Heuristic checks against the master"));
  if ((p.orphans || []).length) chips.push(chip(p.orphans.length + " short bullet endings", "warn"));
  $("#pvStats").innerHTML = chips.join("");
  $("#pdf").src = r.url + "#toolbar=0&navpanes=0&view=FitH";
  const op = $("#openPdf"); op.hidden = false; op.href = r.url;
  const li = (a) => a.map((x) => `<li>${x}</li>`).join("");
  let h = "";
  h += `<details${(c.untraceable || []).length ? " open" : ""}><summary>Numbers not found in MASTER_SOURCE.md (${(c.untraceable || []).length})</summary><ul>${li((c.untraceable || []).map(esc)) || "<li class='muted'>None</li>"}</ul></details>`;
  h += `<details><summary>Skills not in your profile (${(c.truthfulness || []).length})</summary><p class="muted small">From the engine's truthfulness check against config/profile.yaml. Formatting artifacts are fine; real overclaims are not.</p><ul>${li((c.truthfulness || []).map(esc)) || "<li class='muted'>None</li>"}</ul></details>`;
  const dr = (c.drift || []).filter((d) => d.tag !== "undeclared"); const und = (c.drift || []).length - dr.length;
  h += `<details${dr.length ? " open" : ""}><summary>Number checks (${dr.length})${und ? ` and ${und} reworded lines` : ""}</summary><p class="muted small">Each number should sit next to the fact it counts. 'Reworded' lines are simply not word-for-word from the master, which is expected for hand-written text.</p><ul>${li(dr.map((d) => chip(d.tag, "warn") + " " + esc(d.msg) + (d.text ? `<br><span class="muted">${esc(d.text.slice(0, 90))}…</span>` : ""))) || "<li class='muted'>None</li>"}</ul></details>`;
  if ((p.orphans || []).length) h += `<details open><summary>Short bullet endings (${p.orphans.length})</summary><p class="muted small">These bullets still end with one or two words. Try Type &amp; spacing, or shorten a phrase if the wording allows it.</p><ul>${li(p.orphans.map(esc))}</ul></details>`;
  $("#pvChecks").innerHTML = h; refreshChips();
}

/* ---------------------------------------------------------------- bank */
function reg(o) { S.reg.push(o); return S.reg.length - 1; }
const boldHtml = inlineHtml;
function match(q, ...parts) { return !q || parts.join(" ").toLowerCase().includes(q); }
function usedTags(arr) { return (arr || []).map((n) => `<span class="tag use" title="This exact wording is in the ${esc(n)} draft">in ${esc(n)}</span>`).join(""); }

function renderBank() {
  if (!S.bank) return; S.reg = []; const q = $("#bankSearch").value.trim().toLowerCase(); const t = S.bankTab; let h = "";
  $("#jobSelWrap").hidden = !(t === "bullets" || t === "master");
  if (t === "bullets") {
    S.bank.bullets.forEach((b) => {
      const vs = b.versions.filter((v) => v.text);
      if (q && !match(q, b.title, b.theme, b.sources.join(" "), vs.map((v) => v.text).join(" "), b.notes.join(" "))) return;
      h += `<div class="group"><div class="g-head"><h3>${esc(b.title)}</h3><span class="tag">${esc(b.theme)}</span>${b.sources.map((s) => `<span class="tag">${esc(s)}</span>`).join("")}</div>`;
      if (b.scores.length || b.notes.length) h += `<details class="score-d"><summary>Scores and notes</summary><ul>${b.scores.map((s) => `<li>${esc(s)}</li>`).join("")}${b.notes.map((s) => `<li>${esc(s)}</li>`).join("")}</ul></details>`;
      if (!vs.length) h += `<p class="muted small">No wording written yet for this one (only the master fact; see Master facts).</p>`;
      vs.forEach((v) => { const k = reg({ text: v.text });
        h += `<div class="card${v.kind === "r4" ? " r4" : ""}"><div class="meta">${v.kind === "current" ? '<span class="tag cur">current</span>' : ""}${v.kind === "r4" ? '<span class="tag r4">round 4</span>' : ""}<strong>${esc(v.label)}</strong>${usedTags(v.used_in)}</div><p>${boldHtml(v.text)}</p>${v.note ? `<p class="note">${esc(v.note)}</p>` : ""}<div class="acts"><button data-act="add-bullet" data-k="${k}">Add to resume</button><button data-act="insert" data-k="${k}">Insert at cursor</button><button data-act="copy" data-k="${k}">Copy</button></div></div>`; });
      h += `</div>`;
    });
  } else if (t === "summaries") {
    S.bank.summaries.forEach((s) => {
      if (!match(q, s.label, s.text, s.where || "")) return; const k = reg({ text: s.text });
      h += `<div class="card${s.kind === "r4" ? " r4" : ""}"><div class="meta">${s.kind === "current" ? '<span class="tag cur">current</span>' : ""}${s.kind === "r4" ? '<span class="tag r4">round 4</span>' : ""}<strong>${esc(s.label)}</strong>${s.scores ? `<span class="tag">${esc(s.scores)}</span>` : ""}${usedTags(s.used_in)}</div><p>${esc(s.text)}</p>${s.where ? `<p class="note">${esc(s.where)}</p>` : ""}<div class="acts"><button data-act="use-summary" data-k="${k}">Use as summary</button><button data-act="insert" data-k="${k}">Insert at cursor</button><button data-act="copy" data-k="${k}">Copy</button></div></div>`;
    });
  } else if (t === "skills") {
    h += `<h3 class="chip-group">Whole blocks</h3>`;
    S.bank.skills_blocks.forEach((b) => {
      if (!match(q, b.label, b.lines.join(" "))) return; const k = reg({ lines: b.lines });
      h += `<div class="card"><div class="meta">${b.kind === "current" ? '<span class="tag cur">current</span>' : ""}<strong>${esc(b.label)}</strong>${b.scores ? `<span class="tag">${esc(b.scores)}</span>` : ""}</div><p>${b.lines.map(esc).join("\n")}</p><div class="acts"><button data-act="replace-skills" data-k="${k}">Replace skills section</button><button data-act="append-rows" data-k="${k}">Append all rows</button></div></div>`;
    });
    h += `<h3 class="chip-group">Single rows (from every version)</h3>`;
    S.bank.skill_rows.forEach((r) => {
      if (!match(q, r.text, r.from)) return; const k = reg({ lines: [r.text], text: r.text });
      h += `<div class="card"><p>${esc(r.text)}</p><p class="note">${esc(r.from)}</p><div class="acts"><button data-act="append-rows" data-k="${k}">Add row</button><button data-act="copy" data-k="${k}">Copy</button></div></div>`;
    });
    h += `<h3 class="chip-group">Skill chips: click one to insert it at the cursor (hover to read the caveat)</h3>`;
    S.bank.skill_chips.forEach((g) => {
      const items = g.items.filter((i) => match(q, i, g.group)); if (!items.length) return;
      h += `<div class="chip-group">${esc(g.group)}</div><div class="chipbox">${items.map((i) => { const k = reg({ text: i.replace(/ \((held out|exposure only|platform-level)\)$/, "") }); return `<button data-act="insert" data-k="${k}" title="${/held out|exposure only|platform-level/.test(i) ? "In the master but not claimable as your work without a check" : "In the master"}">${esc(i)}</button>`; }).join("")}</div>`;
    });
  } else if (t === "other") {
    S.bank.other.forEach((o) => {
      if (!match(q, o.label, o.text)) return; const k = reg({ o });
      h += `<div class="card"><div class="meta"><strong>${esc(o.label)}</strong><span class="tag">${esc(o.section)}</span>${usedTags([])}</div><p>${boldHtml(o.text)}</p><div class="acts"><button data-act="add-other" data-k="${k}">Add to ${esc(o.section)}</button><button data-act="copy" data-k="${k}">Copy</button></div></div>`;
    });
  } else if (t === "master") {
    h += `<p class="muted small">Every verified claim from MASTER_SOURCE.md, with the bullet-library variants written for it. These are the facts; edit them into your own words.</p>`;
    S.bank.master_claims.forEach((c) => {
      const vars = S.bank.library_variants[c.id] || [];
      if (!match(q, c.id, c.title, c.text, c.section, vars.map((v) => v.text).join(" "))) return; const k = reg({ text: c.text });
      h += `<details class="card"><summary><strong>${esc(c.id)}</strong> ${esc(c.title)} <span class="muted">${esc(c.text.slice(0, 96))}${c.text.length > 96 ? "…" : ""}</span></summary><p style="margin-top:6px">${esc(c.text)}</p><p class="note">${esc(c.section)}</p><div class="acts"><button data-act="add-bullet" data-k="${k}">Add as bullet</button><button data-act="copy" data-k="${k}">Copy</button></div>`;
      if (vars.length) h += `<div class="chip-group">Library variants (${vars.length})</div>` + vars.map((v) => { const kv = reg({ text: v.text }); return `<div class="card"><div class="meta"><strong>${esc(v.angle || "variant")}</strong>${v.validated ? '<span class="tag use">validated</span>' : ""}</div><p>${esc(v.text)}</p><div class="acts"><button data-act="add-bullet" data-k="${kv}">Add to resume</button><button data-act="copy" data-k="${kv}">Copy</button></div></div>`; }).join("");
      h += `</details>`;
    });
  }
  $("#bankBody").innerHTML = h || `<p class="muted">Nothing matches "${esc(q)}".</p>`;
}
function initBankEvents() {
  $("#bankTabs").addEventListener("click", (e) => { const b = e.target.closest("button[data-b]"); if (!b) return; S.bankTab = b.dataset.b; $$("#bankTabs button").forEach((x) => x.classList.toggle("on", x === b)); renderBank(); $("#bankBody").scrollTop = 0; });
  $("#bankSearch").addEventListener("input", renderBank);
  $("#bankBody").addEventListener("click", async (e) => {
    const b = e.target.closest("button[data-act]"); if (!b || b.dataset.k === undefined) return; const o = S.reg[+b.dataset.k]; const act = b.dataset.act;
    if (!S.doc) { toast("Open a draft first.", true); return; }
    if (act === "add-bullet") addBullet(o.text);
    else if (act === "insert") insertAtCursor(o.text);
    else if (act === "use-summary") setSummary(o.text);
    else if (act === "replace-skills") replaceSkills(o.lines);
    else if (act === "append-rows") appendRows(o.lines);
    else if (act === "add-other") { const x = o.o; const key = x.section.toLowerCase().split(" ")[x.section.toLowerCase().startsWith("professional") ? 1 : 0]; addToSection(key, x.section, x.kind, x.text); }
    else if (act === "copy") { try { await navigator.clipboard.writeText(o.text || (o.o && o.o.text) || ""); toast("Copied"); } catch (er) { toast("Copy blocked by the browser", true); } }
  });
}

/* ---------------------------------------------------------------- library */
function md2html(src) {
  const inline = (s) => { s = esc(s); s = s.replace(/`([^`]+)`/g, "<code>$1</code>"); s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>"); s = s.replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>"); s = s.replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>'); return s.replace(/\[([^\]]+)\]\([^)]*\)/g, "$1"); };
  const L = src.replace(/\r/g, "").split("\n"); let h = "", i = 0, para = [];
  const flush = () => { if (para.length) { h += "<p>" + inline(para.join(" ")) + "</p>"; para = []; } };
  const slug = (t) => t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  while (i < L.length) {
    const l = L[i];
    if (/^```/.test(l)) { flush(); const buf = []; i++; while (i < L.length && !/^```/.test(L[i])) buf.push(L[i++]); i++; h += "<pre>" + esc(buf.join("\n")) + "</pre>"; continue; }
    const hm = /^(#{1,6})\s+(.*)$/.exec(l); if (hm) { flush(); const n = hm[1].length; h += `<h${n} id="${slug(hm[2])}">${inline(hm[2])}</h${n}>`; i++; continue; }
    if (/^\s*([-*_])\1{2,}\s*$/.test(l)) { flush(); h += "<hr>"; i++; continue; }
    if (/^\|/.test(l) && i + 1 < L.length && /^\|?\s*:?-{2,}/.test(L[i + 1])) {
      flush(); const cells = (r) => r.replace(/^\||\|\s*$/g, "").split("|").map((c) => c.trim()); const head = cells(l); i += 2; const rows = [];
      while (i < L.length && /^\|/.test(L[i])) rows.push(cells(L[i++]));
      h += "<table><thead><tr>" + head.map((c) => "<th>" + inline(c) + "</th>").join("") + "</tr></thead><tbody>" + rows.map((r) => "<tr>" + r.map((c) => "<td>" + inline(c) + "</td>").join("") + "</tr>").join("") + "</tbody></table>"; continue;
    }
    if (/^>/.test(l)) { flush(); const buf = []; while (i < L.length && /^>/.test(L[i])) buf.push(L[i++].replace(/^>\s?/, "")); h += "<blockquote>" + inline(buf.join(" ")) + "</blockquote>"; continue; }
    const lm = /^(\s*)([-*]|\d+\.)\s+(.*)$/.exec(l);
    if (lm) {
      flush(); const ordered = /\d/.test(lm[2]); const items = [];
      while (i < L.length) { const m2 = /^(\s*)([-*]|\d+\.)\s+(.*)$/.exec(L[i]); if (m2) { items.push({ ind: m2[1].length, t: m2[3] }); i++; } else if (/^\s{2,}\S/.test(L[i]) && items.length) { items[items.length - 1].t += " " + L[i].trim(); i++; } else break; }
      h += (ordered ? "<ol>" : "<ul>") + items.map((it) => `<li style="margin-left:${Math.min(it.ind, 8) * 6}px">${inline(it.t)}</li>`).join("") + (ordered ? "</ol>" : "</ul>"); continue;
    }
    if (!l.trim()) { flush(); i++; continue; }
    para.push(l.trim()); i++;
  }
  flush(); return h;
}
async function loadFiles() { S.files = await api("/api/files"); renderFiles(); }
function renderFiles() {
  const q = $("#libSearch").value.trim().toLowerCase(); const groups = {};
  S.files.forEach((f) => { if (q && !(f.title + " " + f.group + " " + f.path).toLowerCase().includes(q)) return; (groups[f.group] = groups[f.group] || []).push(f); });
  $("#libFiles").innerHTML = Object.keys(groups).sort().map((g) => `<h4>${esc(g.replace(/^\d+\.\s*/, ""))} (${groups[g].length})</h4>` + groups[g].map((f) => `<button data-p="${esc(f.path)}" class="${f.path === S.libPath ? "on" : ""}" title="${esc(f.path)}">${esc(f.title)}</button>`).join("")).join("") || "<p class='muted'>No files match.</p>";
}
let fileRequest = 0;
async function openFile(path) {
  const request = ++fileRequest;
  try {
    const r = await api("/api/file?path=" + encodeURIComponent(path)); if (request !== fileRequest) return; S.libPath = path;
    const f = S.files.find((x) => x.path === path); $("#libTitle").textContent = f ? f.title : path; $("#libPath").textContent = path;
    $("#libBody").innerHTML = path.endsWith(".yaml") ? `<pre>${esc(r.text)}</pre>` : md2html(r.text); $(".lib-view").scrollTop = 0;
    const heads = $$("#libBody h2, #libBody h3"); const jump = $("#libJump"); jump.hidden = heads.length < 4;
    jump.innerHTML = '<option value="">Jump to…</option>' + heads.map((h) => `<option value="${h.id}">${h.tagName === "H3" ? "  " : ""}${esc(h.textContent.slice(0, 70))}</option>`).join("");
    $("#libCopy").hidden = false; renderFiles();
    if (matchMedia("(max-width:760px)").matches && S.view === "library") $("#libTitle").focus();
  } catch (e) { toast(e.message, true); }
}
function openLibrary(filter) { switchView("library"); $("#libSearch").value = filter || ""; renderFiles(); }
function initLibraryEvents() {
  $("#libSearch").addEventListener("input", renderFiles);
  $("#libFiles").addEventListener("click", (e) => { const b = e.target.closest("button[data-p]"); if (b) openFile(b.dataset.p); });
  $("#libJump").addEventListener("change", (e) => { const el = document.getElementById(e.target.value); if (el) el.scrollIntoView({ block: "start" }); });
  $("#libCopy").addEventListener("click", async () => { try { const r = await api("/api/file?path=" + encodeURIComponent(S.libPath)); await navigator.clipboard.writeText(r.text); toast("Copied the file text"); } catch (e) { toast("Copy blocked by the browser", true); } });
}

/* ---------------------------------------------------------------- scores + questions */
function renderScores() {
  const b = S.bank;
  $("#standing").innerHTML = `<div class="standing">${b.standing.map((s) => `<div class="row"><span class="chip ${s.tag === "Liked" ? "good" : s.tag === "Gap" ? "bad" : "warn"}">${esc(s.tag)}</span><span>${esc(s.text)}</span></div>`).join("")}</div>`;
  $("#boards").innerHTML = b.scoreboards.map((t) => {
    const two = t.head.length === 2 && t.rows.every((r) => typeof r[1] === "number");
    const rows = t.rows.map((r) => `<tr>${r.map((c, i) => { if (i === 0) return `<td>${esc(c)}</td>`; if (two) return `<td class="num"><span class="bar" style="width:${Math.max(4, Math.round(c * 9))}px"></span>${esc(Number(c).toFixed(1))}</td>`; return `<td class="num">${esc(c)}</td>`; }).join("")}</tr>`).join("");
    return `<details class="board"><summary>${esc(t.title)}</summary><p class="muted small">${esc(t.note || "")}</p><div class="table-wrap" tabindex="0" role="region" aria-label="${esc(t.title)}"><table><thead><tr>${t.head.map((h, i) => `<th${i ? ' style="text-align:right"' : ""}>${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div></details>`;
  }).join("");
}
async function renderQuestions() {
  try { const r = await api("/api/answers"); S.answers = r.answers || {}; S.answersLoaded = true; }
  catch (e) { S.answersLoaded = false; $("#answerStatus").textContent = "Answers could not be loaded. Reopen this page to retry."; return; }
  const done = (id) => (S.answers[id] || "").trim().length > 0;
  const r4 = (S.bank.round4 && S.bank.round4.items) || [];
  const needed = (id) => r4.filter((it) => (it.unlock || []).some((u) => u.q === id));
  $("#qList").innerHTML = S.bank.questions.map((q, i) => `<div class="q ${done(q.id) ? "done" : ""}" id="q-${esc(q.id)}" data-id="${esc(q.id)}"><h3>${i + 1}. ${esc(q.q)}</h3><p class="muted small">${esc(q.matters)}</p><textarea data-id="${esc(q.id)}" aria-label="Your answer to question ${i + 1}" placeholder="Your answer">${esc(S.answers[q.id] || "")}</textarea>${needed(q.id).length ? `<div class="needed">Strengthens: ${needed(q.id).map((it) => `<button data-goto="${esc(it.id)}">${esc(it.title)}</button>`).join("")}</div>` : ""}</div>`).join("");
  $("#answerStatus").textContent = "Answers save locally as you type."; updateQCount(); Studio.filterQuestions();
}
function updateQCount() { const n = S.bank.questions.filter((q) => !(S.answers[q.id] || "").trim()).length; $("#qCount").textContent = n ? n : ""; }
let answersChain = Promise.resolve();
function scheduleAnswersSave() {
  if (!S.answersLoaded) return;
  clearTimeout(S.answersT);
  $("#answerStatus").textContent = "Saving answers…";
  S.answersT = setTimeout(() => {
    const answers = {...S.answers};
    answersChain = answersChain.then(async () => {
      try { await api("/api/answers", { answers, saved_at: new Date().toISOString() });
        if (JSON.stringify(answers) === JSON.stringify(S.answers)) $("#answerStatus").textContent = "Answers saved locally.";
      } catch (e) { $("#answerStatus").textContent = "Not saved: " + e.message; toast("Answers not saved: " + e.message, true); }
    });
  }, 400);
}
function setNotesStatus(text, state) {
  const el = $("#notesStatus");
  el.textContent = text;
  el.className = state || "muted";
}
function updateNotesLength() {
  const n = $("#ownerNotes").value.length;
  $("#notesLength").textContent = `${n.toLocaleString()} / 50,000`;
}
async function loadNotes(force) {
  if (S.notesDirty || (S.notesLoaded && !force)) return;
  $("#ownerNotes").disabled = true; $("#saveNotes").disabled = true; S.notesLoaded = false;
  setNotesStatus("Loading saved note...", "muted");
  try {
    const r = await api("/api/notes");
    if (!S.notesDirty) {
      S.ownerNotes = r.text || "";
      $("#ownerNotes").value = S.ownerNotes;
      updateNotesLength();
      setNotesStatus(r.modified ? `Saved locally ${r.modified}` : "No note saved yet.", r.modified ? "saved" : "muted");
      S.notesLoaded = true;
      $("#ownerNotes").disabled = false; $("#saveNotes").disabled = false;
    }
  } catch (e) {
    setNotesStatus("Could not load note: " + e.message, "err");
  }
}
function queueNotesSave() {
  S.ownerNotes = $("#ownerNotes").value;
  S.notesRevision += 1;
  S.notesDirty = true;
  updateNotesLength();
  setNotesStatus("Unsaved changes; saving shortly...", "saving");
  clearTimeout(S.notesT);
  S.notesT = setTimeout(saveNotes, 650);
}
let notesChain = Promise.resolve();
function saveNotes() {
  if (!S.notesLoaded) return;
  clearTimeout(S.notesT);
  const text = $("#ownerNotes").value;
  const revision = S.notesRevision;
  S.ownerNotes = text;
  setNotesStatus("Saving locally...", "saving");
  notesChain = notesChain.then(async () => { try {
    const r = await api("/api/notes", { text });
    S.notesLoaded = true;
    if (revision === S.notesRevision && text === $("#ownerNotes").value) {
      S.notesDirty = false;
      setNotesStatus(`Saved locally${r.modified ? ` at ${r.modified}` : ""}. I'll read this on your next turn.`, "saved");
    }
  } catch (e) {
    S.notesDirty = true;
    setNotesStatus("Save failed: " + e.message, "err");
  } });
  return notesChain;
}
function initNotesEvents() {
  $("#ownerNotes").addEventListener("input", queueNotesSave);
  $("#saveNotes").addEventListener("click", saveNotes);
}
function initQuestionEvents() {
  $("#qList").addEventListener("input", (e) => {
    const t = e.target; if (!t.matches("textarea")) return; S.answers[t.dataset.id] = t.value; t.closest(".q").classList.toggle("done", !!t.value.trim()); updateQCount(); scheduleAnswersSave();
  });
  $("#qList").addEventListener("focusout", () => Studio.filterQuestions());
  $("#qList").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-goto]"); if (!b) return; switchView("review"); Review.go(b.dataset.goto);
  });
}

/* ---------------------------------------------------------------- modal, views, theme */
let modalTrigger = null;
function openModal(title, html, onClick) {
  if ($("#modal").hidden) modalTrigger = document.activeElement;
  $("#mTitle").textContent = title; $("#mBody").innerHTML = html; $("#modal").hidden = false; $("#mBody").onclick = onClick || null; $("#mClose").focus();
  $("main").inert = true; $(".studio-nav").inert = true;
}
function closeModal() {
  $("#modal").hidden = true; $("#mBody").onclick = null; $("#mBody").replaceChildren();
  $("main").inert = false; $(".studio-nav").inert = false;
  if (modalTrigger?.isConnected) modalTrigger.focus();
}
let draftLoad, evidenceLoad, evidenceReady = false;
function loadWorkspace() {
  if (!draftLoad) {
    draftLoad = Promise.all([Studio.loadCatalog(), (async () => {
      const last = lsGet("rw-draft", "general"), list = await loadDraftList(last);
      const name = list.some((d) => d.name === last) ? last : list[0]?.name;
      if (name) await openDraft(name); else emptyEditor();
    })()]).catch((e) => { draftLoad = null; toast("Could not load the draft workspace: " + e.message, true); });
  }
}
function loadEvidence() {
  if (!evidenceLoad) {
    evidenceLoad = (async () => {
      S.bank = await api("/api/bank"); masterNums = new Set(S.bank.master_numbers);
      renderScores(); await renderQuestions(); await Review.init(S.bank);
      if (S.doc) { renderBank(); refreshChips(); }
      evidenceReady = true; Studio.overview();
    })().catch((e) => { evidenceLoad = null; toast("Could not load the wording bank: " + e.message, true); });
  }
}
function switchView(v, push = true, focus = true) {
  if (!Studio.views.includes(v)) v = "overview";
  if (push && location.hash !== "#" + v) history.pushState(null, "", "#" + v);
  if ($("#v-notes").classList.contains("on") && v !== "notes" && S.notesDirty) saveNotes();
  if (v !== "workshop") clearTimeout(S.renderT);
  S.view = v; Studio.menu(false);
  $$(".tab").forEach((t) => { const on = t.dataset.view === v; t.classList.toggle("on", on); if (on) t.setAttribute("aria-current", "page"); else t.removeAttribute("aria-current"); });
  $$(".view").forEach((s) => s.classList.toggle("on", s.id === "v-" + v)); lsSet("rw-view", v);
  document.title = $(".tab.on").childNodes[0].textContent.trim() + " · Resume Workshop";
  if (focus) { window.scrollTo(0, 0); $("#main").focus({preventScroll:true}); }
  if (["overview", "workshop", "templates", "review"].includes(v)) loadWorkspace();
  if (["overview", "workshop", "scores", "questions", "review"].includes(v)) loadEvidence();
  if (v === "review") Review.show();
  if (v === "overview") Studio.overview();
  if (v === "templates") { Studio.gallery(); TemplateMaker.pending(); }
  if (v === "workshop" && S.doc) {
    $$("#structEd textarea").forEach(autosize);
    if (!S.previewed && !S.rendering) doRender(false);
  }
  if (v === "library" && !S.files.length) loadFiles().catch((e) => toast("Library unavailable: " + e.message, true));
  if (v === "questions" && evidenceReady) { if (!S.answersLoaded) renderQuestions(); else { syncQuestions(); Studio.filterQuestions(); } }
  if (v === "notes") loadNotes(true);
}
function syncQuestions() {
  $$("#qList textarea").forEach((t) => { const v = S.answers[t.dataset.id] || ""; if (t.value !== v) t.value = v; t.closest(".q").classList.toggle("done", !!v.trim()); });
}
function formatShortcut(e, undoable) {
  const k = e.key.toLowerCase();
  if ((!e.ctrlKey && !e.metaKey) || e.altKey || !["b","i"].includes(k)) return false;
  e.preventDefault(); toggleEmphasis(e.target, k === "b" ? 2 : 1, undoable); return true;
}
function toggleEmphasis(ta, size, undoable = false) {
  const v = ta.value, selection = v.slice(ta.selectionStart,ta.selectionEnd);
  if (!selection.trim() || selection.includes("\n")) { toast("Select words on one line first."); ta.focus(); return; }
  const offset = v.lastIndexOf("\n",ta.selectionStart-1)+1, next = v.indexOf("\n",ta.selectionEnd);
  const end = next < 0 ? v.length : next, runs = inlineRuns(v.slice(offset,end));
  const plainOffset = (pos) => runs.reduce((n,[s,,start]) => n+Math.min(s.length,Math.max(0,pos-offset-start)),0);
  const from = plainOffset(ta.selectionStart), to = plainOffset(ta.selectionEnd);
  if (from === to) return;
  const parts = []; let pos = 0;
  for (const [s,style] of runs) {
    const a = Math.min(s.length,Math.max(0,from-pos)), b = Math.min(s.length,Math.max(0,to-pos));
    parts.push([s.slice(0,a),style,false],[s.slice(a,b),style,true],[s.slice(b),style,false]); pos += s.length;
  }
  const add = parts.some(([s,style,on]) => on && s.trim() && !(style & size)), merged = [];
  for (const [s,old,on] of parts) {
    if (!s) continue;
    const style = !on ? old : add ? old | size : old & ~size, last = merged[merged.length-1];
    if (last && last[1] === style) last[0] += s; else merged.push([s,style]);
  }
  // Map the visible selection back into the new Markdown, including when a span was split into two.
  let out = "", left = 0, right = 0; pos = 0;
  for (const [s,style] of merged) {
    const mark = "*".repeat(style), core = s.trim(), lead = s.length - s.trimStart().length;
    for (const [part,m] of [[s.slice(0,lead),""],[core,mark],[s.slice(lead+core.length),""]]) {
      if (!part) continue;
      out += m;
      if (pos <= from && from < pos+part.length) left = out.length+from-pos;
      if (pos < to && to <= pos+part.length) right = out.length+to-pos;
      out += part+m; pos += part.length;
    }
  }
  if (plainInline(out) !== runs.map(([s]) => s).join("")) { toast("Select the words without the literal asterisks."); return; }
  if (undoable) pushUndo();
  ta.setRangeText(out,offset,end,"end");
  ta.setSelectionRange(offset+left,offset+right);
  ta.dispatchEvent(new Event("input", { bubbles: true })); ta.focus();
}
function setTheme(t) { document.documentElement.dataset.theme = t; $("#themeBtn").textContent = t === "dark" ? "Light mode" : "Dark mode"; lsSet("rw-theme", t); }

/* ---------------------------------------------------------------- init */
function init() {
  setTheme(lsGet("rw-theme", matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  Studio.init();
  $("#themeBtn").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
  $$(".paneswitch button").forEach((b) => b.addEventListener("click", () => Studio.pane(b.dataset.pane)));
  $("#mClose").addEventListener("click", closeModal); $("#modal").addEventListener("click", (e) => { if (e.target.id === "modal") closeModal(); });
  document.addEventListener("keydown", (e) => {
    if (!$("#modal").hidden) {
      if (e.key === "Escape") { closeModal(); return; }
      if (e.key === "Tab") {
        const nodes = $$("#modal button:not(:disabled), #modal a[href], #modal input:not(:disabled), #modal select:not(:disabled), #modal textarea:not(:disabled), #modal summary, #modal iframe").filter((el) => el.getClientRects().length);
        const first = nodes[0], last = nodes[nodes.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      if ($("#v-notes").classList.contains("on")) saveNotes();
      else if (S.view === "workshop") save();
    }
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      if ($("#v-notes").classList.contains("on")) saveNotes();
      else if (S.view === "workshop") doRender(false);
    }
  });
  $("#modeStruct").addEventListener("click", () => setMode("struct")); $("#modeMd").addEventListener("click", () => setMode("md"));
  $("#renderBtn").addEventListener("click", () => doRender(false)); $("#exportBtn").addEventListener("click", () => doRender(true));
  $("#newBtn").addEventListener("click", () => newDraft("blank")); $("#dupBtn").addEventListener("click", () => newDraft("dup"));
  $("#delBtn").addEventListener("click", deleteDraft); $("#histBtn").addEventListener("click", showHistory); $("#undoBtn").addEventListener("click", undo);
  async function changeDraft(e) {
    const name = e.target.value;
    if (await save()) { try { await openDraft(name); } catch (err) { toast(err.message, true); } }
    $("#galleryDraft").value = $("#draftSel").value = S.name;
  }
  $("#draftSel").addEventListener("change", changeDraft); $("#galleryDraft").addEventListener("change", changeDraft);
  $(".draft-menu").addEventListener("click", (e) => { if (e.target.closest("button")) $(".draft-menu").open = false; });
  $$("[data-lib]").forEach((b) => b.addEventListener("click", () => openLibrary(b.dataset.lib)));
  initEditorEvents(); initPrintSettings(); initBankEvents(); initLibraryEvents(); initQuestionEvents(); initNotesEvents();
  window.addEventListener("beforeunload", (e) => {
    if (S.dirty || S.notesDirty) { e.preventDefault(); e.returnValue = ""; }
  });
  const firstView = Studio.address() || lsGet("rw-view", "overview");
  if (!Studio.address()) history.replaceState(null, "", "#" + (Studio.views.includes(firstView) ? firstView : "overview"));
  switchView(firstView, false, false);
}
init();
