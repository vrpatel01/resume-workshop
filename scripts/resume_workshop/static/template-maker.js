"use strict";
/* Private reference -> editable proposal -> explicit publication. No provider connection. */
const TemplateMaker = (() => {
  let choices, kinds, layouts = [], inboxRequest = 0;
  const endpoint = (id, action = "") => `/api/template-requests/${encodeURIComponent(id)}${action ? "/" + action : ""}`;
  const labels = {sans: "Sans serif", serif: "Serif", mono: "Monospace", single: "One column",
    left: "Left sidebar", right: "Right", centre: "Centred", centred: "Centred", editorial: "Left aligned",
    cap: "Top rule", split: "Split header", inset: "Inset", underline: "Underlined", short: "Short rule",
    overline: "Rule above", band: "Shaded band", plain: "Plain", inline: "Inline", below: "Below entry",
    margin: "In margin", stacked: "Stacked", columns: "Label and value"};

  function configure(options, sections, catalog) {
    choices = options; kinds = sections; layouts = catalog; $("#newTemplate").disabled = !choices;
  }
  async function pending() {
    const request = ++inboxRequest;
    try {
      const list = await api("/api/template-requests");
      if (request !== inboxRequest) return;
      $("#templateInbox").hidden = !list.length;
      $("#requestList").innerHTML = list.map((r) => `<button data-request="${esc(r.id)}">${esc(r.name)} <span class="muted small">· ${r.kind === "blank" ? "From scratch" : esc(r.kind.toUpperCase())}</span></button>`).join("");
    } catch (e) { toast("Template inbox unavailable: " + e.message, true); }
  }
  async function open(id) {
    try { edit(await api(endpoint(id))); } catch (e) { toast(e.message, true); pending(); }
  }
  function readFile(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(",")[1]);
      reader.onerror = () => reject(new Error("Could not read the selected file."));
      reader.readAsDataURL(file);
    });
  }
  function start() {
    openModal("Create a template", `<form id="makerStart" class="maker-form">
      <p>Start from scratch or use a file as a visual reference. The result is a layout, not a copy of the resume inside it.</p>
      <label>Template name<input id="makerName" type="text" maxlength="64" required placeholder="e.g. Editorial sidebar"></label>
      <label id="baseLayoutLabel">Starting layout<select id="baseLayout"><option value="">Blank layout</option>${layouts.map((t) => `<option value="${esc(t.id)}">${esc(t.name)}</option>`).join("")}</select></label>
      <label>Reference file <span class="muted small">Optional · PDF up to 4 MiB or UTF-8 .tex up to 256 KiB</span>
        <input id="makerFile" type="file" accept=".pdf,.tex"></label>
      <label id="makerPermissionLabel" class="confirm-line" hidden><input id="makerPermission" type="checkbox"> I own this file or have permission to use it as a layout reference.</label>
      <label>Design direction <span class="muted small">Optional · included in the local agent brief</span>
        <textarea id="makerDirection" rows="2" maxlength="1200" placeholder="Keep the narrow skills column, but use darker headings."></textarea></label>
      <p class="muted small">No file is sent to an AI service. The local reference copy is removed when you publish or discard the proposal. Your original file is untouched.</p>
      <div class="maker-actions"><button type="submit" class="primary" id="makerCreate">Create proposal</button><span id="makerStatus" role="status"></span></div></form>`);
    const form = $("#makerStart"), fileInput = $("#makerFile"), permission = $("#makerPermission"), status = $("#makerStatus");
    fileInput.onchange = () => {
      const attached = !!fileInput.files.length; $("#baseLayoutLabel").hidden = attached;
      $("#makerPermissionLabel").hidden = !attached; permission.required = attached; permission.checked = false;
    };
    form.onsubmit = async (e) => {
      e.preventDefault();
      const button = $("#makerCreate"), file = fileInput.files[0];
      button.disabled = true; status.textContent = file ? "Inspecting local layout…" : "Preparing layout…";
      try {
        const kind = file ? file.name.split(".").pop().toLowerCase() : "blank";
        if (file && (!["pdf", "tex"].includes(kind) || file.size === 0 || file.size > (kind === "pdf" ? 4 * 1024 * 1024 : 256 * 1024))) {
          throw new Error("Choose a non-empty PDF up to 4 MiB or a .tex file up to 256 KiB.");
        }
        const data = await api("/api/template-requests", {kind, base: !file && $("#baseLayout").value || undefined, name: $("#makerName").value.trim(),
          direction: $("#makerDirection").value, permitted: permission.checked, content: file ? await readFile(file) : undefined});
        pending(); if (form.isConnected) edit(data);
      } catch (err) { status.textContent = err.message; button.disabled = false; }
    };
  }
  function edit(data) {
    const r = data.recipe;
    const select = (key, title) => `<label>${title}<select data-setting="${key}">${choices[key].map((v) =>
      `<option value="${v}"${r[key] === v ? " selected" : ""}>${key === "columns" && v === "right" ? "Right sidebar" : esc(labels[v] || v)}</option>`).join("")}</select></label>`;
    openModal("Review template proposal", `<div class="maker-form" id="makerEdit">
      <p>${data.signals.map(esc).join(" ")}</p>
      ${data.direction ? `<p class="direction"><strong>Your direction:</strong> ${esc(data.direction)}</p>` : ""}
      <div class="maker-grid"><label>Template name<input type="text" id="recipeName" maxlength="64" value="${esc(r.name)}"></label>
        ${select("columns", "Page layout")}${select("body_font", "Body type")}<label>Accent colour<input type="color" id="recipeAccent" value="${esc(r.accent)}"></label></div>
      <fieldset id="railFields"><legend>Sidebar</legend><label>Width (% of text area)<input type="number" id="recipeWidth" min="26" max="42" value="${r.sidebar_percent}"></label>
        <p class="muted small">Only sections that actually exist in your draft move here.</p>
        <div class="section-checks">${kinds.map((k) => `<label><input type="checkbox" data-rail="${k}"${r.sidebar_sections.includes(k) ? " checked" : ""}>${esc(k)}</label>`).join("")}</div></fieldset>
      <details class="maker-more"><summary>Type, headings and section order</summary><div class="maker-grid">
        ${select("heading_font", "Heading type")}${select("masthead", "Name and contact block")}${select("headings", "Section headings")}${select("dates", "Date position")}${select("skills", "Skill groups")}</div>
        <label>Sections to put first, in order<input type="text" id="recipeFirst" value="${esc(r.first_sections.join(", "))}"></label>
        <p class="muted small">Use comma-separated keys: ${esc(kinds.join(", "))}. Other sections keep their order.</p></details>
      <details class="maker-more"><summary>Ask me or another local agent to refine it</summary>
        <p>Copy this message into a conversation with an agent that can read this checkout. Nothing is sent automatically.</p>
        <textarea id="makerBrief" readonly rows="3" aria-label="Message for a local agent">${esc(data.prompt)}</textarea>
        <div class="maker-actions"><button id="copyBrief">Copy agent request</button><button id="reloadProposal">Reload agent changes</button></div>
        <label>Or paste the agent’s layout JSON<textarea id="agentRecipe" spellcheck="false" rows="3" placeholder="Paste the complete version 1 recipe"></textarea></label>
        <button id="importRecipe">Load and save these settings</button></details>
      <div class="maker-actions"><button id="previewProposal">Preview sample</button><button id="saveProposal">Save for later</button>
        <button id="publishProposal" class="primary" disabled>Add to gallery</button></div>
      <p class="maker-feedback" id="proposalStatus" role="status"></p>
      <div id="proposalPaper" class="proposal-paper" hidden><img alt="First page of a fictional resume in your proposed layout"></div>
      <button id="discardProposal" class="linkbtn">Discard proposal and local reference copy</button></div>`);
    const root = $("#makerEdit"), status = $("#proposalStatus"), publish = $("#publishProposal"), paper = $("#proposalPaper");
    let revision = data.revision, generation = 0, dirty = false, writing = false;
    const value = () => {
      const out = {...r, name: $("#recipeName").value.trim(), accent: $("#recipeAccent").value.toUpperCase(),
        sidebar_percent: Number($("#recipeWidth").value),
        first_sections: $("#recipeFirst").value.split(",").map((s) => s.trim()).filter(Boolean)};
      $$("[data-setting]", root).forEach((el) => { out[el.dataset.setting] = el.value; });
      const railKeys = $$("[data-rail]:checked", root).map((el) => el.dataset.rail);
      out.sidebar_sections = [...r.sidebar_sections.filter((k) => railKeys.includes(k)), ...railKeys.filter((k) => !r.sidebar_sections.includes(k))];
      return out;
    };
    const railVisibility = () => { $("#railFields").hidden = $("[data-setting=columns]", root).value === "single"; };
    railVisibility();
    root.oninput = (e) => {
      if (e.target.id === "agentRecipe" || e.target.id === "makerBrief") return;
      dirty = true; generation++; publish.disabled = true; paper.hidden = true; railVisibility();
      status.textContent = "Settings changed. Preview the sample before adding this layout.";
    };
    async function sample() {
      const seq = ++generation;
      publish.disabled = true; status.textContent = "Preparing a fictional sample…";
      try {
        const result = await api(endpoint(data.id, "preview"), {recipe: value()});
        if (!root.isConnected || seq !== generation) return;
        const img = $("img", paper); img.src = result.image; paper.hidden = false; publish.disabled = false;
        status.textContent = "Sample ready. Adding this layout will not apply it to any draft.";
      } catch (e) { if (root.isConnected && seq === generation) { paper.hidden = true; status.textContent = e.message; } }
    }
    async function write(action, recipe, reloadForm = false) {
      if (writing) return;
      writing = true; root.inert = true;
      try {
        const result = await api(endpoint(data.id, action), {recipe, revision});
        if (action === "publish") {
          if (root.isConnected) closeModal();
          $("#templateFilter").value = "custom"; $("#templateSearch").value = "";
          await Studio.loadCatalog(); toast(`${result.name} added. Preview it with a draft when you’re ready.`);
        } else if (action === "discard") {
          if (root.isConnected) closeModal(); toast("Proposal discarded. Your original file was not changed.");
        } else if (root.isConnected) {
          revision = result.revision; dirty = false;
          if (reloadForm) edit(result);
          else status.textContent = "Proposal saved locally. Find it under Continue a template.";
        }
        pending();
      } catch (e) { status.textContent = e.message; } finally { writing = false; root.inert = false; }
    }
    $("#previewProposal").onclick = sample;
    $("#saveProposal").onclick = () => write("save", value());
    publish.onclick = () => write("publish", value());
    $("#discardProposal").onclick = () => { if (confirm("Discard this proposal and its local reference copy? Your original file stays untouched.")) write("discard"); };
    $("#copyBrief").onclick = async () => {
      try { await navigator.clipboard.writeText(data.prompt); status.textContent = "Agent request copied. Paste it into your local agent conversation."; }
      catch { $("#makerBrief").select(); status.textContent = "The brief is selected. Copy it with your keyboard."; }
    };
    $("#reloadProposal").onclick = () => { if (!dirty || confirm("Replace unsaved controls with the proposal on disk?")) open(data.id); };
    $("#importRecipe").onclick = async () => {
      try { const json = JSON.parse($("#agentRecipe").value); await write("save", json, true); }
      catch { status.textContent = "Paste a complete JSON object, without Markdown fences."; }
    };
    sample();
  }
  async function downloadTex() {
    if (!S.doc) return;
    const button = $("#latexDownload"), status = $("#latexStatus"); button.disabled = true;
    try {
      const response = await fetch("/api/latex-source", {method:"POST", headers:{"Content-Type":"application/json"},
        body: JSON.stringify({md:currentMd(), template:S.template, typography:S.typography})});
      if (!response.ok) throw new Error((await response.json()).error);
      const url = URL.createObjectURL(await response.blob()), a = document.createElement("a");
      a.href = url; a.download = "resume-latex.zip"; document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 30000); status.textContent = "Source downloaded. No LaTeX was run.";
    } catch (e) { status.textContent = e.message; } finally { button.disabled = !S.doc; }
  }
  function init() {
    $("#newTemplate").onclick = start; $("#latexDownload").onclick = downloadTex;
    $("#requestList").onclick = (e) => { const b = e.target.closest("[data-request]"); if (b && choices) open(b.dataset.request); };
  }
  return {init, configure, pending};
})();
