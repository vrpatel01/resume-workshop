"""HTTP and browser journeys against a disposable workshop; no owner files or profile."""
import importlib.util
import json
import os
import re
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEXT = "Example Writer\nEngineer\nwriter@example.org\n\n## Education\nDegree example\n\n## Projects\n- Built a catalogue.\n"


@pytest.fixture
def workshop(tmp_path, monkeypatch):
    monkeypatch.setenv("RESUME_HOME", str(tmp_path))
    spec = importlib.util.spec_from_file_location("isolated_workshop", ROOT / "scripts/resume_workshop/serve.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.ensure_dirs()
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "profile.yaml").write_text("skills: []\n", encoding="utf-8")
    mod.DRAFT_STORE.save("Example draft", TEXT)
    mod.WORDING.write_text(json.dumps({"questions": [{"id": "test", "q": "Which method?", "matters": "Explains the work."}],
                                      "scoreboards": [{"title": "Earlier wording", "head": ["Round", "Score"], "rows": [["First", 7]]}]}))
    mod.ROUND4.write_text(json.dumps({"items": [{"id": "summary", "title": "Opening line", "group": "summary",
                                                "candidates": [{"id": "a", "label": "Short", "text": "Builds catalogues.", "recommended": True}]}]}))
    pre = tmp_path / "previews"
    pre.mkdir()
    with ThreadingHTTPServer(("127.0.0.1", 0), mod.Handler) as srv:
        srv.renderer = mod.RenderService(tmp_path, mod.EXPORTS, pre)
        t = threading.Thread(target=srv.serve_forever)
        t.start()
        try:
            yield f"http://127.0.0.1:{srv.server_port}", mod
        finally:
            srv.shutdown()
            t.join()


def send(base, path, body=None, origin=None):
    req = Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                  headers={"Origin": origin or base, "Content-Type": "application/json"})
    with urlopen(req, timeout=30) as resp:
        return json.load(resp) if "json" in resp.headers["Content-Type"] else resp.read()


def test_catalog_samples_and_validated_exports_use_distinct_files(workshop):
    base, mod = workshop
    catalog = send(base, "/api/templates")
    for template in catalog["templates"]:
        assert send(base, f"/samples/{template['id']}.png").startswith(b"\x89PNG")
    request = {"md": TEXT, "export": "Example draft"}
    original = send(base, "/api/render", request)
    project = send(base, "/api/render", {**request, "template": "portfolio"})
    assert original["pdf"]["pages"] == project["pdf"]["pages"] == 1
    assert original["export"]["url"] == "/exports/Example%20draft.pdf"
    assert project["export"]["url"] == "/exports/templates/portfolio/Example%20draft.pdf"
    for result in (original, project):
        assert send(base, result["export"]["url"]) == send(base, result["url"])
    pdf = (mod.EXPORTS / "templates" / "portfolio" / "Example draft.pdf")
    old = pdf.read_bytes()
    blocked = send(base, "/api/render", {**request, "md": TEXT + "\n## Skills\nTools: UnverifiedTool\n", "template": "portfolio"})
    assert not blocked["ok"] and "export" not in blocked and pdf.read_bytes() == old
    assert blocked["blocking_skills"] == ["UnverifiedTool"]
    assert "Remove from Skills" in blocked["error"] and "--force" not in blocked["error"]
    with pytest.raises(HTTPError) as err:
        send(base, "/api/render", {**request, "template": "not-a-template"})
    assert err.value.code == 400
    with pytest.raises(HTTPError) as err:
        send(base, "/api/draft/template", {"name": "Example draft", "template": "portfolio"}, "https://example.org")
    assert err.value.code == 403
    assert mod.DRAFT_STORE.load("Example draft")["template"] == "original"


@pytest.mark.browser
def test_select_bullets_fix_blocker_and_export_only_the_current_draft(workshop):
    import io
    import zipfile

    import pdfplumber

    pw = pytest.importorskip("playwright.sync_api")
    base, mod = workshop
    md = (TEXT + "\n### Hidden project\n- Private unused detail & a --> delimiter.\n"
          "\n## Professional Experience\n### Developer, Example\n- Counted records.\n- Counted records.\n"
          "\n## Skills\nTools: UnverifiedTool, Python\n")
    (mod.ROOT / "config" / "profile.yaml").write_text("skills: [Python]\n", encoding="utf-8")
    mod.DRAFT_STORE.save("Example draft", md)
    mod.DRAFT_STORE.save("Independent", md)
    mod.ROUND4.write_text(json.dumps({"items": [
        {"id": "records", "group": "experience", "job": "example", "title": "Counting", "evidence": [],
         "candidates": [{"id": "a", "label": "Earlier", "text": "Counted records."},
                        {"id": "b", "label": "Simpler", "text": "Counted invoices."}]},
        {"id": "held", "group": "experience", "job": "example", "title": "Restricted", "needs_owner": "Confirm first",
         "evidence": [], "candidates": [{"id": "a", "label": "Held", "text": "Unconfirmed."}]}]}))
    with pw.sync_playwright() as engine:
        if not Path(engine.chromium.executable_path).exists():
            pytest.skip("Playwright Chromium is not installed")
        browser = engine.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        page.goto(base + "/#workshop")
        pw.expect(page.locator("#buildIssue")).to_contain_text("Not in your verified skills profile: UnverifiedTool")
        page.locator("#autoRender").uncheck()
        page.locator("#editBlockedSkill").click()
        skill = page.locator("#structEd textarea:focus")
        assert skill.evaluate("(t) => t.value.slice(t.selectionStart,t.selectionEnd)") == "UnverifiedTool"
        skill.fill("Tools: Python")
        page.locator("#hideRepeats").click()
        pw.expect(page.locator("#bulletCount")).to_have_text("3 of 4 bullets included")
        page.locator(".paneswitch [data-pane=bank]").click()
        card = page.locator("#bankBody .card").filter(has_text="Counted records.").first
        card.get_by_text("Add to resume").click()
        pw.expect(page.locator("#toast")).to_have_text("This bullet is already included for this role.")
        page.locator(".paneswitch [data-pane=editor]").click()
        rows = page.locator(".ln.b")
        rows.nth(1).locator("[data-include]").uncheck()
        rows.nth(2).get_by_text("Choose wording").click()
        pw.expect(page.locator("#wordingTopic option")).to_have_count(1)
        page.locator("#wordingOptions .card").filter(has_text="Simpler").get_by_role("button").click()
        page.locator("#modeMd").click()
        pw.expect(page.locator("#mdArea")).to_have_value(re.compile(r"<!-- workshop:off Private unused detail &amp; a --&gt; delimiter\. -->"))
        page.locator("#exportBtn").click()
        pw.expect(page.locator("#exportLink")).to_be_visible(timeout=30000)
        with pdfplumber.open(io.BytesIO(send(base, page.locator("#exportLink").get_attribute("href")))) as pdf:
            text = "\n".join(p.extract_text() for p in pdf.pages)
        saved = mod.DRAFT_STORE.load("Example draft")["md"]
        with zipfile.ZipFile(io.BytesIO(send(base, "/api/latex-source", {"md":saved}))) as kit:
            tex = kit.read("resume-content.tex").decode()
        for output in (text, tex):
            assert "Counted invoices." in output and "Built a catalogue." in output
            assert all(x not in output for x in ("Counted records.", "Private unused", "Hidden project", "workshop:off", "UnverifiedTool"))
        page.reload()
        pw.expect(page.locator("#bulletCount")).to_have_text("2 of 4 bullets included")
        assert not rows.nth(3).locator("[data-include]").is_checked()
        rows.nth(1).locator("[data-include]").check()
        pw.expect(rows.nth(1).locator("textarea")).to_have_value("Private unused detail & a --> delimiter.")
        page.locator("#undoBtn").click()
        pw.expect(rows.nth(1).locator("[data-include]")).not_to_be_checked()
        assert mod.DRAFT_STORE.load("Independent")["md"] == md and not mod.REVIEW.exists()
        browser.close()


@pytest.mark.parametrize(("resource", "first", "second"), [
    ("notes", {"text": "Keep this note."}, {"text": "Stale edit."}),
    ("answers", {"answers": {"q": "First answer"}}, {"answers": {}}),
    ("review", {"items": {"summary": {"pick": "a"}}}, {"items": {}}),
])
def test_stale_tab_cannot_overwrite_saved_owner_work(workshop, resource, first, second):
    base, _ = workshop
    path = "/api/" + resource
    with urlopen(base + path) as resp:
        tag = resp.headers["ETag"]
    send(base, path, first)
    req = Request(base + path, data=json.dumps(second).encode(),
                  headers={"Origin": base, "If-Match": tag, "Content-Type": "application/json"})
    with pytest.raises(HTTPError) as err:
        urlopen(req)
    assert err.value.code == 409
    key = next(iter(first))
    assert send(base, path)[key] == first[key]


@pytest.mark.browser
def test_group_move_italic_and_apply_only_a_summary_to_the_grouped_draft(workshop):
    base, mod = workshop
    pw = pytest.importorskip("playwright.sync_api")
    md = (TEXT + "\n## Summary\nOriginal opening.\n\n## Experience\n### Engineer, Studio\n"
          "- First story.\n- Second story.\n<!-- workshop:off Keep this unused. -->\n"
          "### Intern, Archive\n- Different employer.\n")
    mod.DRAFT_STORE.save("Example draft", md)
    mod.save_review({"items": {"summary": {"pick":"custom", "text":"My saved wording."}}, "settings": {"draft":"Example draft"}})
    state = mod.REVIEW.read_bytes()
    with pw.sync_playwright() as engine:
        if not Path(engine.chromium.executable_path).exists():
            pytest.skip("Playwright Chromium is not installed")
        browser = engine.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        page.goto(base + "/#workshop")
        pw.expect(page.locator("#saveState")).to_contain_text("Loaded Example draft")
        page.locator("#autoRender").uncheck()
        add_project = page.locator(".ln.h3 [data-act=new-project]").first
        for name in ("Catalogue", "Search"):
            add_project.click()
            page.get_by_role("textbox", name="Project name", exact=True).last.fill(name)
        controls = page.locator("select[data-project-to]")
        controls.nth(0).select_option(label="Catalogue")
        controls.nth(0).select_option(label="Search")
        # Group arrows move the heading and its contents, not a bare label.
        page.locator(".ln.h4").last.get_by_role("button", name="Move up").click()
        row = page.locator(".ln.b").filter(has=page.locator("textarea")).filter(has_text="Second story.").first
        ta = row.locator("textarea")
        ta.evaluate("(t)=>{t.focus();t.setSelectionRange(0,6)}")
        row.locator("[data-act=italic]").click()
        pw.expect(ta).to_have_value("*Second* story.")
        ta.press("Control+b")
        pw.expect(ta).to_have_value("***Second*** story.")
        ta.press("Control+i")
        pw.expect(ta).to_have_value("**Second** story.")
        ta.evaluate("(t)=>t.setSelectionRange(2,5)")
        ta.press("Control+b")
        pw.expect(ta).to_have_value("Sec**ond** story.")
        page.locator(".ln.h4").first.locator("[data-act=project-bullet]").click()
        page.locator("#structEd textarea:focus").fill("Extra search detail.")
        page.locator("#modeMd").click()
        raw = page.locator("#mdArea")
        grouped = raw.input_value()
        assert ("#### Search\n- Sec**ond** story.\n- Extra search detail.\n#### Catalogue\n- First story." in grouped
                and "### Intern, Archive\n- Different employer." in grouped)
        page.locator("#modeStruct").click()
        page.locator(".paneswitch [data-pane=bank]").click()
        pw.expect(page.locator("#jobSel option", has_text="Engineer, Studio / Search")).to_have_count(1)
        page.evaluate("location.hash='review'")
        pw.expect(page.locator("#rvMain .cand[data-c=a]")).to_be_visible()
        page.once("dialog", lambda d: d.accept())
        page.locator(".cand[data-c=a] [data-act=summary-only]").click()
        pw.expect(page.locator("#v-workshop")).to_be_visible()
        updated = mod.DRAFT_STORE.load("Example draft")["md"]
        assert updated == grouped.replace("Original opening.", "Builds catalogues.")
        assert mod.REVIEW.read_bytes() == state
        page.reload()
        pw.expect(page.get_by_role("textbox", name="Project name", exact=True)).to_have_count(2)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()


@pytest.mark.browser
def test_contact_entries_round_trip_through_edit_undo_export_and_an_empty_header(workshop):
    import io
    import pdfplumber

    pw = pytest.importorskip("playwright.sync_api")
    base, mod = workshop
    md = TEXT.replace("writer@example.org", "writer@example.org | Northbridge").replace("\n\n## Projects", "\n\n\n## Projects")
    mod.DRAFT_STORE.save("Example draft", md)
    with pw.sync_playwright() as engine:
        if not Path(engine.chromium.executable_path).exists():
            pytest.skip("Playwright Chromium is not installed")
        browser = engine.chromium.launch(ignore_default_args=["--hide-scrollbars"])
        page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        page.goto(base + "/#workshop")
        page.locator("#autoRender").uncheck()
        add = page.get_by_role("button", name="+ Add contact", exact=True)
        edit = page.locator('[data-act="contact-edit"]')
        dialog = page.get_by_role("dialog")
        label = dialog.get_by_label("Display text")
        url = dialog.get_by_label("Link (optional)")
        add.click()
        pw.expect(label).to_be_focused()
        label.fill("Work | samples")
        url.fill("ftp://example.org")
        dialog.get_by_role("button", name="Add to header").click()
        pw.expect(url).to_have_attribute("aria-invalid", "true")
        pw.expect(edit).to_have_count(2)
        url.fill("example.org/work_(v2)?a=1&b=2")
        url.press("Enter")
        target = "https://example.org/work_(v2)?a=1&b=2"
        link = page.locator("#contactLinks").get_by_role("link", name="Work | samples")
        pw.expect(link).to_have_attribute("href", target)
        pw.expect(edit.last).to_be_focused()
        page.locator("#exportBtn").click()
        pw.expect(page.locator("#exportLink")).to_be_visible(timeout=30000)
        saved = mod.DRAFT_STORE.load("Example draft")["md"]
        assert saved == md.replace(" | Northbridge", r" | Northbridge | [Work \| samples](https://example.org/work_\(v2\)?a=1&b=2)")
        with pdfplumber.open(io.BytesIO(send(base, page.locator("#exportLink").get_attribute("href")))) as pdf:
            p, = pdf.pages
            assert {a["uri"] for a in p.hyperlinks} == {target, "mailto:writer@example.org"}
            assert "Northbridge | Work | samples" in p.extract_text()
        page.reload()
        edit.last.click()
        pw.expect(url).to_have_value(target)
        label.fill("Portfolio")
        dialog.get_by_role("button", name="Cancel").click()
        pw.expect(link).to_be_visible()
        edit.first.click()
        url.fill("")
        dialog.get_by_role("button", name="Save contact").click()
        pw.expect(page.locator("#contactLinks a")).to_have_count(1)
        page.locator("#undoBtn").click()
        pw.expect(page.locator("#contactLinks a")).to_have_count(2)
        for _ in range(3):
            edit.last.click()
            dialog.get_by_role("button", name="Remove contact").click()
        pw.expect(add).to_be_focused()
        page.locator("#exportBtn").click()
        pw.expect(page.locator("#exportLink")).to_be_visible(timeout=30000)
        empty = mod.DRAFT_STORE.load("Example draft")["md"]
        assert empty == md.replace("writer@example.org | Northbridge\n", "")
        assert mod.parse_md(empty)["sections"][0]["name"] == "Education"
        page.reload()
        pw.expect(edit).to_have_count(0)
        pw.expect(page.get_by_role("textbox", name="Section name").first).to_have_value("Education")
        add.click()
        label.fill("Northbridge")
        dialog.get_by_role("button", name="Add to header").click()
        page.locator("#modeMd").click()
        pw.expect(page.locator("#mdArea")).to_have_value(md.replace("writer@example.org | Northbridge", "Northbridge"))
        browser.close()


@pytest.mark.browser
def test_editor_print_settings_contact_links_and_individual_interests(workshop):
    import io
    import pdfplumber

    pw = pytest.importorskip("playwright.sync_api")
    base, mod = workshop
    md = (TEXT.replace("writer@example.org", "writer+cv@example.org | https://www.linkedin.com/in/example-reader/?id=2&v=1")
          + "\n## Interests\nTable Tennis, Manga, Reading\n")
    mod.DRAFT_STORE.save("Example draft", md)
    with pw.sync_playwright() as engine:
        if not Path(engine.chromium.executable_path).exists():
            pytest.skip("Playwright Chromium is not installed")
        browser = engine.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        page.goto(base + "/#workshop")
        fields = page.locator("input[data-interest]")
        pw.expect(fields).to_have_count(3)
        pw.expect(fields.first).to_have_value("Table Tennis")
        page.locator("#autoRender").uncheck()
        page.locator("#typeToggle").click()
        page.locator("#typeSize").fill("11")
        page.locator("#typeMargin").fill("14")
        page.locator("#typeLeading").fill("1.4")
        with page.expect_response(lambda r: r.url.endswith("/api/render") and r.request.post_data_json.get("typography", {}).get("body_pt") == 11):
            page.get_by_role("button", name="Apply & preview").click()
        assert mod.DRAFT_STORE.load("Example draft")["md"] == md
        email = "mailto:writer+cv@example.org"
        linkedin = "https://www.linkedin.com/in/example-reader/?id=2&v=1"
        pw.expect(page.locator("#contactLinks a").first).to_have_attribute("href", email)
        pw.expect(page.locator("#contactLinks a").last).to_have_attribute("href", linkedin)
        assert page.locator("#contactLinks a").first.evaluate("(a) => getComputedStyle(a).textDecorationLine") == "none"
        fields.nth(1).fill("Graphic novels")
        page.get_by_role("button", name="Remove interest 3").click()
        fields.nth(1).press("Enter")
        fields.last.fill("Bird watching")
        page.locator("#modeMd").click()
        pw.expect(page.locator("#mdArea")).to_have_value(re.compile("Table Tennis, Graphic novels, Bird watching"))
        page.locator("#exportBtn").click()
        pw.expect(page.locator("#exportLink")).to_be_visible(timeout=30000)
        with pdfplumber.open(io.BytesIO(send(base, page.locator("#exportLink").get_attribute("href")))) as pdf:
            p = pdf.pages[0]
            assert {a["uri"] for a in p.hyperlinks} == {email, linkedin}
            assert "Table Tennis, Graphic novels, Bird watching" in p.extract_text()
            assert "linkedin.com/in/example-reader" in p.extract_text() and "?id=2" not in p.extract_text()
            for link in p.hyperlinks:
                assert not any(abs(line["x0"] - link["x0"]) < 1 and abs(line["x1"] - link["x1"]) < 1
                               and abs(line["top"] - link["bottom"]) < 5 for line in p.lines)
            assert next(w["size"] for w in p.extract_words(extra_attrs=["size"]) if w["text"] == "Bird") == pytest.approx(11)
        page.reload()
        pw.expect(fields.last).to_have_value("Bird watching")
        page.locator("#typeToggle").click()
        pw.expect(page.locator("#typeSize")).to_have_value("11")
        page.locator("#typeReset").click()
        pw.expect(page.locator("#typeSize")).to_have_value("")
        assert mod.DRAFT_STORE.load("Example draft")["typography"] == {}
        page.locator("#modeMd").click()
        page.locator("#mdArea").fill(md + "<!-- workshop:off An earlier interest -->\n")
        page.locator("#modeStruct").click()
        pw.expect(fields).to_have_count(4)
        pw.expect(page.locator("[data-interest-on]")).not_to_be_checked()
        fields.first.fill("Tennis")
        page.locator("#modeMd").click()
        pw.expect(page.locator("#mdArea")).to_have_value(re.compile("Tennis, Manga, Reading\n<!-- workshop:off An earlier interest -->"))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()


@pytest.mark.browser
def test_gallery_review_editor_and_notes_on_narrow_screen(workshop):
    pw = pytest.importorskip("playwright.sync_api")
    base, mod = workshop
    with pw.sync_playwright() as engine:
        if not Path(engine.chromium.executable_path).exists():
            pytest.skip("Playwright Chromium is not installed")
        browser = engine.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844}, has_touch=True, reduced_motion="reduce")
        errors, builds = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: builds.append(r.url) if r.url.endswith("/api/render") else None)
        page.goto(base + "/#notes")
        note = page.locator("#ownerNotes")
        note.fill("A private test note.")
        page.locator("#saveNotes").click()
        page.wait_for_function("document.querySelector('#notesStatus').className === 'saved'")
        assert not builds
        page.reload()
        pw.expect(note).to_have_value("A private test note.")

        def navigate(view):
            page.locator("#menuToggle").click()
            page.locator(f".tab[data-view={view}]").click()
            pw.expect(page.locator("#v-" + view)).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), view

        navigate("review")
        page.locator("#rvQueueToggle").click()
        page.locator(".rv-row").first.click()
        page.locator("[data-act=pick]").first.click()
        pw.expect(page.locator("#rvProgressText")).to_have_text("1 of 1 decided")
        navigate("questions")
        page.locator("#qList textarea").fill("Interviewed readers.")
        page.locator("#questionFilter").select_option("done")
        pw.expect(page.locator("#answerStatus")).to_have_text("Answers saved locally.")
        navigate("scores")
        page.locator(".board summary").click()
        pw.expect(page.locator(".board table")).to_be_visible()
        navigate("library")
        page.locator("#libSearch").fill("Example draft")
        page.locator("#libFiles button").first.click()
        pw.expect(page.locator("#libBody")).to_contain_text("Built a catalogue.")
        navigate("overview")
        pw.expect(page.locator("#homeDraft")).to_have_text("Example draft")
        navigate("templates")
        page.locator("#templateSearch").fill("Project Portfolio")
        pw.expect(page.locator(".template-card")).to_have_count(1)
        page.locator("[data-preview=portfolio]").click()
        pw.expect(page.locator("#applyLayout")).to_be_enabled(timeout=30000)
        assert mod.DRAFT_STORE.load("Example draft")["template"] == "original"
        page.locator("#applyLayout").click()
        pw.expect(page.locator("#v-workshop")).to_be_visible()
        pw.expect(page.locator("#activeTemplate")).to_have_text("Project Portfolio")
        assert mod.DRAFT_STORE.load("Example draft")["md"] == TEXT
        # Hold the automatic preview open. An explicit export must still reach the server.
        page.add_init_script("""const realFetch = window.fetch;
        window.fetch = async (...args) => {
          if (args[0] === '/api/render' && !JSON.parse(args[1].body).export && !window.releasePreview)
            await new Promise(resolve => { window.releasePreview = resolve; });
          return realFetch(...args);
        };""")
        page.reload()
        pw.expect(page.locator("#activeTemplate")).to_have_text("Project Portfolio")
        page.wait_for_function("typeof window.releasePreview === 'function'")
        page.locator("#exportBtn").click()
        pw.expect(page.locator("#exportLink")).to_be_visible(timeout=30000)
        assert send(base, page.locator("#exportLink").get_attribute("href")).startswith(b"%PDF-")
        page.evaluate("window.releasePreview()")
        for width in (320, 768, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            for view in ("overview", "review", "workshop", "templates", "library", "scores", "questions", "notes"):
                page.evaluate("(v) => location.hash = v", view)
                pw.expect(page.locator("#v-" + view)).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, view)
        assert not errors
        browser.close()


@pytest.mark.browser
def test_create_from_tex_resume_agent_handoff_and_hide_restore(workshop):
    import io
    import zipfile

    pw = pytest.importorskip("playwright.sync_api")
    base, mod = workshop
    with pw.sync_playwright() as engine:
        if not Path(engine.chromium.executable_path).exists():
            pytest.skip("Playwright Chromium is not installed")
        browser = engine.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844}, has_touch=True, accept_downloads=True)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(base + "/#templates")
        page.locator("#templateFilter").select_option("two")
        pw.expect(page.locator(".template-card")).to_have_count(3)
        page.locator("[data-hide=margin-notes]").click()
        page.reload()
        page.locator("#templateFilter").select_option("hidden")
        page.locator("[data-hide=margin-notes]").click()
        page.locator("#newTemplate").click()
        page.locator("#makerName").fill("My sidebar")
        page.locator("#makerFile").set_input_files({
            "name": "personal.tex", "mimeType": "text/plain",
            "buffer": b"\\documentclass{article}\n\\columnratio{.34}\n\\begin{document}Private body\\end{document}"})
        page.locator("#makerPermission").check()
        page.locator("#makerCreate").click()
        pw.expect(page.locator("[data-setting=columns]")).to_have_value("left")
        page.locator("summary", has_text="another local agent").click()
        pw.expect(page.locator("#makerBrief")).to_have_value(re.compile(r"Process local Resume Workshop template request"))
        page.locator("#saveProposal").click()
        pw.expect(page.locator("#proposalStatus")).to_contain_text("saved locally")
        page.locator("#mClose").click()
        page.reload()
        page.locator("#requestList button").click()
        page.locator("[data-setting=columns]").select_option("right")
        page.locator("#previewProposal").click()
        pw.expect(page.locator("#publishProposal")).to_be_enabled(timeout=30000)
        page.locator("#publishProposal").click()
        pw.expect(page.locator("#templateFilter")).to_have_value("custom")
        page.locator("[data-preview^=custom-]").click()
        pw.expect(page.locator("#applyLayout")).to_be_enabled(timeout=30000)
        page.locator("#applyLayout").click()
        pw.expect(page.locator("#activeTemplate")).to_have_text("My sidebar")
        page.locator("#exportBtn").click()
        pw.expect(page.locator("#exportLink")).to_be_visible(timeout=30000)
        assert send(base, page.locator("#exportLink").get_attribute("href")).startswith(b"%PDF-")
        assert mod.DRAFT_STORE.load("Example draft")["md"] == TEXT
        page.goto(base + "/#templates")
        page.locator(".latex-help summary").click()
        with page.expect_download() as downloaded:
            page.locator("#latexDownload").click()
        with zipfile.ZipFile(io.BytesIO(downloaded.value.path().read_bytes())) as kit:
            assert b"Built a catalogue." in kit.read("resume-content.tex")
        assert not errors and page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()


@pytest.mark.browser
def test_final_wording_feedback_tone_picks_and_project_consent(workshop):
    import shutil

    pw = pytest.importorskip("playwright.sync_api")
    real = os.environ.get("RESUME_REAL_HOME")
    if not real or not (Path(real) / "data/resumes/workshop/round5.json").exists():
        pytest.skip("acceptance check against the owner's data: set RESUME_REAL_HOME to the real data home")
    base, mod = workshop
    source = Path(real) / "data/resumes/workshop"
    for src, dst in ((source / "round4.json", mod.ROUND4), (source / "round5.json", mod.ROUND5)):
        shutil.copyfile(src, dst)
    mod.FINAL_REPORTS.mkdir(parents=True)
    name = "01-recruiter.md"
    shutil.copyfile(Path(real) / "docs/research/resume-reviews/2026-12-01-wording" / name, mod.FINAL_REPORTS / name)
    with pw.sync_playwright() as engine:
        if not Path(engine.chromium.executable_path).exists():
            pytest.skip("Playwright Chromium is not installed")
        browser = engine.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(base + "/#review")
        page.locator("#rvPanel").click()
        page.locator(".final-panel summary", has_text="Corporate recruiter").click()
        page.locator(f"[data-report='{name}']").click()
        pw.expect(page.locator("#mBody .md")).to_contain_text("screener")
        page.locator("#backPanel").click()
        page.locator("[data-item=summary]").click()
        page.locator("#rvTone").select_option("bold")
        pw.expect(page.locator(".rv-cands .cand")).to_have_count(1)
        page.locator("main").focus()
        page.keyboard.press("1")
        pw.expect(page.locator(".cand[data-c=v5proof] .use")).to_have_attribute("aria-pressed", "true")
        page.wait_for_function("document.querySelector('#rvProgressText').textContent.startsWith('1 of')")
        page.locator("#rvProjects").click()
        page.locator(".rv-row[data-id=lata]").click()
        page.once("dialog", lambda d: d.dismiss())
        page.locator(".cand[data-c=b] .use").click()
        pw.expect(page.locator(".cand[data-c=b] .use")).to_have_attribute("aria-pressed", "false")
        page.once("dialog", lambda d: d.accept())
        with page.expect_response(lambda r: r.url.endswith("/api/review") and r.request.method == "POST"):
            page.locator(".cand[data-c=b] .use").click()
        persisted = send(base, "/api/review")["items"]
        assert persisted["summary"]["pick"] == "v5proof" and persisted["lata"]["pick"] == "b"
        composed = send(base, "/api/compose", {"base": "Example draft", "use_recommended": False})["md"]
        assert "grew its automated suite to 512 tests" in composed and "keyword ranking" in composed
        assert "### V-Mate" not in composed and mod.DRAFT_STORE.load("Example draft")["md"] == TEXT
        page.reload()
        pw.expect(page.locator(".cand[data-c=b] .use")).to_have_attribute("aria-pressed", "true")
        assert not errors and page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        browser.close()
