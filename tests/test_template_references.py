import base64
import io
import json
import zipfile

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from scripts.resume_workshop.storage import DraftConflict
from scripts.resume_workshop.template_requests import TemplateRequests
from src.resume.custom_templates import format_from_recipe, starter_recipe, validate_recipe
from src.resume.latex_source import source_kit
from src.resume.templates import get_format


def _pdf(with_text=True):
    dest = io.BytesIO()
    pdf = Canvas(dest, pagesize=A4)
    if with_text:
        pdf.setFillColorRGB(.12, .28, .3)
        pdf.setFont("Times-Bold", 24)
        pdf.drawCentredString(297, 780, "Private Reference Name")
        pdf.setFont("Times-Roman", 11)
        for i in range(12):
            pdf.drawString(36, 694 - i * 22, "Private reference tools")
            pdf.drawString(205, 694 - i * 22, "Separate right-hand account of private reference experience.")
    else:
        pdf.rect(40, 50, 200, 400)
    pdf.showPage()
    pdf.save()
    return dest.getvalue()


def _upload(raw, kind="pdf"):
    return {"kind": kind, "name": "Field layout", "content": base64.b64encode(raw).decode(), "permitted": True}


def test_pdf_becomes_geometry_not_prose_and_raw_copy_is_removed_on_publication(tmp_path, monkeypatch):
    monkeypatch.setenv("RESUME_HOME", str(tmp_path))
    store = TemplateRequests(tmp_path)
    data = store.create(_upload(_pdf()))
    r = data["recipe"]
    assert r["columns"] == "left" and r["heading_font"] == "serif" and r["masthead"] == "centre"
    assert r["accent"] != starter_recipe()["accent"]
    assert "Private Reference Name" not in json.dumps(data)
    bundle = store.inbox / data["id"]
    assert (bundle / "reference.pdf").is_file() and (bundle / "brief.txt").is_file()
    assert data["id"] in data["prompt"] and not list(store.catalog.glob("*.json"))
    # Simulate another local agent editing the proposal, not publishing it.
    (bundle / "proposal.json").write_text(json.dumps({**r, "name": "Refined by owner", "columns": "right"}))
    with pytest.raises(DraftConflict):
        store.save(data["id"], r, data["revision"], publish=True)
    fresh = TemplateRequests(tmp_path).detail(data["id"])
    result = store.save(data["id"], fresh["recipe"], fresh["revision"], publish=True)
    assert get_format(result["template"]).layout.rail == "right"
    assert not bundle.exists() and not store.pending()
    assert "Private Reference" not in next(store.catalog.glob("*.json")).read_text()


def test_scan_gets_manual_fallback_and_invalid_uploads_leave_no_request(tmp_path):
    store = TemplateRequests(tmp_path)
    scan = store.create(_upload(_pdf(with_text=False)))
    assert "No usable text layer" in scan["signals"][0]
    store.discard(scan["id"], scan["revision"])
    for data in ({**_upload(b"%PDF-ignored"), "permitted": False},
                 _upload(b"%PDF-invalid"), _upload(b"not latex", "tex"),
                 _upload(b"x" * (256 * 1024 + 1), "tex")):
        with pytest.raises(ValueError):
            store.create(data)
    assert not store.pending()


def test_tex_recognises_only_style_and_recipe_rejects_non_layout_fields(tmp_path):
    store = TemplateRequests(tmp_path)
    tex = br"""\documentclass{article}
% \columnratio{0.25}
\definecolor{accent}{HTML}{223344}
\columnratio{0.65}
\begin{document}\input{unavailable-personal-fragment}\end{document}"""
    data = store.create(_upload(tex, "tex"))
    assert data["recipe"]["columns"] == "right" and data["recipe"]["sidebar_percent"] == 35
    assert data["recipe"]["accent"] == "#223344"
    assert "unavailable-personal-fragment" not in json.dumps(data)
    for patch in ({"file": "not-a-style"}, {"accent": "#ffffff"}, {"sidebar_percent": True},
                  {"sidebar_sections": ["not-a-section"]}, {"columns": "right", "sidebar_sections": []}):
        with pytest.raises(ValueError):
            validate_recipe({**data["recipe"], **patch})
    assert format_from_recipe("proposal", data["recipe"]).layout.rail == "right"


def test_native_tex_kit_contains_only_escaped_draft_content_and_real_column_inputs():
    md = ("Writer\nEngineer\nlocal@example.org | [Portfolio & *CV*](https://example.org/cv?a=1&b=2) | [other@example.org]()"
          "\n## Skills\nTools: C_1 & C#\n## Work Experience\n- Improved **20%**.\n## Notebook\nKeep {this} \\word.")
    with zipfile.ZipFile(io.BytesIO(source_kit(md, "margin-notes", {"body_pt": 10.5, "line_height": 1.4, "margin_mm": 12}))) as kit:
        files = {f: kit.read(f).decode() for f in kit.namelist()}
    assert r"\begin{paracol}{2}" in files["resume.tex"] and r"\input{resume-sidebar.tex}" in files["resume.tex"]
    assert r"C\_1 \& C\#" in files["resume-sidebar.tex"] and "Work Experience" not in files["resume-sidebar.tex"]
    assert r"\textbf{20\%}" in files["resume-main.tex"]
    assert r"Keep \{this\} \textbackslash{}word." in files["resume-main.tex"]
    assert r"\href{mailto:local@example.org}{local@example.org}" in files["resume-header.tex"]
    assert r"\href{https://example.org/cv?a=1\&b=2}{Portfolio \& *CV*}" in files["resume-header.tex"]
    assert "mailto:other" not in files["resume-header.tex"]
    assert r"margin=12mm" in files["resume.tex"] and r"\fontsize{10.5pt}{14.7pt}" in files["resume.tex"]
    assert all(txt in files["resume-content.tex"] for txt in ("Writer", "Tools:", "Improved", "Notebook"))


def test_copy_starts_from_the_chosen_layout_without_changing_the_original(tmp_path):
    base = get_format("studio-rail")
    store = TemplateRequests(tmp_path)
    proposal = store.create({"kind": "blank", "name": "My rail", "base": base.id})
    r = proposal["recipe"]
    assert r["columns"] == "left" and r["first_sections"] == list(base.priority)
    store.save(proposal["id"], {**r, "columns": "right"}, proposal["revision"], publish=True)
    assert get_format(base.id) == base and base.layout.rail == "left"
