"use strict";
/* Workspace navigation and presentation choices. A gallery preview never saves a draft. */
const Studio = (() => {
  let catalog = [], sources = {}, applying = false, hidden = new Set();
  const views = ["overview", "review", "workshop", "templates", "library", "scores", "questions", "notes"];
  const address = () => views.includes(location.hash.slice(1)) ? location.hash.slice(1) : null;
  const layoutName = (id) => catalog.find((t) => t.id === id)?.name || "Original";

  function menu(open) {
    $("#menuToggle").setAttribute("aria-expanded", String(open));
    $(".studio-nav").classList.toggle("menu-open", open);
  }
  function pane(which) {
    if (which === "preview" && matchMedia("(min-width:1001px)").matches) which = "editor";
    $("#panes").dataset.pane = which;
    $$(".paneswitch button").forEach((b) => {
      b.classList.toggle("on", b.dataset.pane === which);
      b.setAttribute("aria-pressed", String(b.dataset.pane === which));
    });
    if (which === "editor" && S.doc) $$("#structEd textarea").forEach(autosize);
  }
  function overview() {
    $("#homeDraft").textContent = S.name || "No draft selected";
    $("#homeMeta").textContent = S.doc ? `${layoutName(S.template)} layout · ${S.doc.sections.length} sections` : "Create a draft in the editor to get started.";
    $("#homeOutline").innerHTML = S.doc ? S.doc.sections.map((s) => `<span>${esc(s.name)}</span>`).join("") : "";
    $("#homeReview").textContent = $("#rvProgressText").textContent || "No wording decisions yet.";
    const remaining = $("#qCount").textContent;
    $("#homeQuestions").textContent = S.answersLoaded ? (remaining ? `${remaining} unanswered questions` : "All questions answered") : "View the owner question sheet";
  }
  function context() {
    $("#activeTemplate").textContent = layoutName(S.template);
    $("#latexDownload").disabled = !S.doc;
    $("#galleryContext").textContent = S.missingTemplate ? "Saved layout unavailable here; previewing Original." : S.name ? `In use: ${layoutName(S.template)}` : "No draft selected";
    overview();
    if ($("#v-templates").classList.contains("on")) gallery();
  }
  function gallery() {
    const query = $("#templateSearch").value.trim().toLowerCase();
    const filter = $("#templateFilter").value;
    const list = catalog.filter((t) => hidden.has(t.id) === (filter === "hidden") &&
      (filter !== "two" || t.columns === 2) && (filter !== "one" || t.columns === 1) &&
      (filter !== "custom" || t.source === "custom") &&
      [t.name, t.description, t.best_for, t.lead, t.columns === 2 ? "two columns" : "one column"].join(" ").toLowerCase().includes(query));
    const order = (t) => t.id === S.template ? 0 : t.source === "custom" ? 1 : t.columns === 2 ? 2 : 3;
    list.sort((a, b) => order(a) - order(b));
    $("#columnHint").hidden = !list.some((t) => t.columns === 2);
    $("#galleryCount").textContent = `${list.length} of ${catalog.length} layouts · ${catalog.filter((t) => hidden.has(t.id)).length} hidden`;
    $("#templateGrid").innerHTML = list.map((t) => {
      const current = S.doc && !S.missingTemplate && S.template === t.id, src = sources[t.source];
      return `<article class="template-card${current ? " current" : ""}">
        <a class="paper-well" href="/samples/${esc(t.id)}.png" target="_blank" rel="noopener" aria-label="Open full ${esc(t.name)} example page"><img width="562" height="795" loading="lazy" decoding="async" src="/samples/${esc(t.id)}.png" alt="Example page in the ${esc(t.name)} layout"></a>
        <div class="template-copy"><div class="template-title"><h2>${esc(t.name)}</h2>${current ? '<span class="chip good">In use</span>' : ""}</div>
        <p>${esc(t.description)}</p><dl><dt>Layout</dt><dd>${t.columns === 2 ? "Two columns" : "One column"}</dd><dt>Best for</dt><dd>${esc(t.best_for)}</dd><dt>Leads with</dt><dd>${esc(t.lead)}</dd></dl>
        ${src ? `<a class="source-link" href="${esc(src.url)}" target="_blank" rel="noreferrer">Format guidance: ${esc(src.name)}</a>` : `<span class="source-link muted">${t.source === "custom" ? "Your local template" : "Workshop design"}</span>`}
        <div class="layout-actions"><button data-preview="${esc(t.id)}"${S.doc ? "" : " disabled"}>Preview with my draft</button>
        <button class="ghost" data-hide="${esc(t.id)}" aria-label="${hidden.has(t.id) ? "Restore" : "Hide"} ${esc(t.name)}">${hidden.has(t.id) ? "Restore" : "Hide"}</button></div></div></article>`;
    }).join("") || `<p class="empty-state">${filter === "hidden" ? "No hidden layouts match." : "No layouts match. Clear the search, change the filter, or create a template."}</p>`;
  }
  async function loadCatalog() {
    const r = await api("/api/templates");
    catalog = r.templates; sources = r.sources; TemplateMaker.configure(r.recipe_options, r.section_keys, catalog); context();
  }
  function filterQuestions() {
    const v = $("#questionFilter").value, cards = $$("#qList .q");
    cards.forEach((card) => { card.hidden = v !== "all" && card.classList.contains("done") !== (v === "done"); });
    $("#qEmpty").hidden = !S.answersLoaded || cards.some((card) => !card.hidden);
  }
  async function preview(id) {
    if (!S.doc) return;
    const name = S.name, md = currentMd(), typography = S.typography, t = catalog.find((x) => x.id === id);
    if (!t) return;
    openModal(t.name, `<p class="muted">Preview for <strong>${esc(name)}</strong>. Your saved layout and text have not changed.</p>
      <div id="layoutResult" role="status">Building your PDF…</div>
      <div class="row"><button id="applyLayout" class="primary" disabled>${S.template === id && !S.missingTemplate ? "Open in editor" : "Use this layout"}</button></div>`);
    const target = $("#layoutResult"), apply = $("#applyLayout");
    apply.onclick = async () => {
      if (applying || S.name !== name) return;
      applying = true; apply.disabled = true;
      try {
        if (S.template !== id || S.missingTemplate) await api("/api/draft/template", { name, template: id });
        S.template = id; S.missingTemplate = ""; resetPreview(); context(); closeModal(); pane("preview");
        if (result && S.name === name && md === currentMd() && typography === S.typography) showRender(result);
        switchView("workshop");
        toast(`${t.name} is in use for ${name}.`);
      } catch (e) { target.textContent = "Could not apply layout: " + e.message; apply.disabled = false; }
      finally { applying = false; }
    };
    let result;
    try {
      result = await api("/api/render", { md, template: id, typography });
      if (!target.isConnected || $("#modal").hidden) return;
      if (!result.ok) throw new Error(result.error);
      const pages = result.pdf?.pages;
      target.innerHTML = `<p>${pages ? pages + (pages === 1 ? " page" : " pages") : "Page count unavailable"} · <a href="${esc(result.url)}" target="_blank" rel="noopener">Open full PDF</a></p>
        <iframe class="layout-preview" title="${esc(t.name)} draft preview" src="${esc(result.url)}#toolbar=0&view=FitH"></iframe>`;
      apply.disabled = false;
    } catch (e) {
      if (!target.isConnected) return;
      target.textContent = "PDF unavailable. You can still choose this layout and edit the draft. " + e.message;
      apply.disabled = false;
    }
  }
  function init() {
    try { hidden = new Set(JSON.parse(lsGet("rw-hidden-layouts", "[]"))); } catch { hidden = new Set(); }
    TemplateMaker.init();
    $("#menuToggle").onclick = () => menu($("#menuToggle").getAttribute("aria-expanded") !== "true");
    $("#studioNav").onclick = (e) => { if (e.target.closest("a")) menu(false); };
    window.addEventListener("hashchange", () => { const v = address(); if (v) switchView(v, false); });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && $(".studio-nav").classList.contains("menu-open")) { menu(false); $("#menuToggle").focus(); }
    });
    $("#templateSearch").oninput = gallery;
    $("#templateFilter").onchange = gallery;
    $("#templateGrid").onclick = (e) => {
      const b = e.target.closest("button"); if (!b) return;
      if (b.dataset.preview) preview(b.dataset.preview);
      if (b.dataset.hide) {
        const id = b.dataset.hide, restore = hidden.has(id); if (restore) hidden.delete(id); else hidden.add(id);
        lsSet("rw-hidden-layouts", JSON.stringify([...hidden])); gallery(); $("#templateFilter").focus();
        toast(restore ? "Layout restored." : "Layout hidden. Restore it under Hidden layouts.");
      }
    };
    $("#questionFilter").onchange = filterQuestions;
    $("#rvQueueToggle").onclick = () => {
      const open = !$("#rv").classList.contains("queue-open"); $("#rv").classList.toggle("queue-open", open);
      $("#rvQueueToggle").setAttribute("aria-expanded", String(open));
      $("#rvQueueToggle").textContent = open ? "Hide decision list" : "Show decision list";
    };
    $("#rvList").addEventListener("click", (e) => {
      if (e.target.closest(".rv-row") && $("#rv").classList.contains("queue-open")) $("#rvQueueToggle").click();
    });
  }
  return { address, context, filterQuestions, gallery, init, layoutName, loadCatalog, menu, overview, pane, views };
})();
