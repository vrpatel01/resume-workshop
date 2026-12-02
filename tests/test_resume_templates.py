"""Exercise the PDF format contract with synthetic drafts and actual PDF text/geometry."""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pdfplumber

from src.resume import build_flavor
from src.resume.pdf_generator import generate_resume_pdf, render_format_pdf
from src.resume.templates import DEFAULT_TEMPLATE, get_format, get_template, template_catalog
from src.resume.typography import Typography
from src.resume.updater import ResumeDocument


HEADER = "Alex Example\nAnalyst\nalex@example.test"
BLOCKS = {
    "Field Notes": ["- Kept the first notebook."],
    "Professional Summary": ["An analyst working with field records."],
    "Selected Projects": ["### Mapbook | Python", "- Printed **42%** of the maps."],
    "Community Service": ["- Catalogued donated books."],
    "Education": ["### Science, Hill College (2017 - 2020)"],
    "Technical Skills": ["Languages: Python, SQL", "Tools: Plotter"],
    "Publications": ["- Published the atlas index."],
    "Consulting Engagements": ["- Checked a boundary survey."],
    "Technical Projects": ["- Tested a cartography tool."],
    "Leadership": ["- Coordinated archive volunteers."],
    "Research Experience": ["- Compared field measurements."],
    "Professional Experience": ["### Analyst, North Lab (2023 - Present | Northbridge)",
                                "*An independent laboratory*", "- Indexed the records.", "- Archived the index."],
    "Selected Achievements": ["- Completed the winter survey."],
    "Colophon": ["Evidence: https://example.test/maps?id=42&view=full"],
}
SAMPLE = HEADER + "".join("\n\n## " + title + "\n" + "\n".join(lines) for title, lines in BLOCKS.items())
LEADS = {
    "original": ("Field Notes", "Professional Summary"),
    "chronological": ("Professional Experience", "Education"),
    "profile": ("Professional Summary", "Professional Experience"),
    "technical": ("Technical Skills", "Selected Projects"),
    "portfolio": ("Selected Projects", "Technical Projects"),
    "graduate": ("Education", "Selected Projects"),
    "research": ("Research Experience", "Publications"),
    "leadership": ("Leadership", "Selected Achievements"),
    "consulting": ("Consulting Engagements", "Selected Projects"),
    "hybrid": ("Technical Skills", "Professional Experience"),
    "service": ("Community Service", "Leadership"),
}
RAILS = {
    "margin-notes": ("Experience", "Skills", "right", 0.30),
    "studio-rail": ("Projects", "Skills", "left", 0.28),
    "research-spread": ("Experience", "Research", "right", 0.40),
}
COLUMN_SAMPLE = HEADER + """
## Field Notes
Firstnote
## Education
Schoolmark
## Research
Labmark
## Projects
Projectmark
## Skills
Tools: **Kitmark**
## Experience
Workmark
## Publications
Papermark
## Field Notes
Lastnote
"""


def _text(pdf):
    return "\n".join(page.extract_text() or "" for page in pdf.pages)


class TestResumeTemplates(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.out = str(self.root / "sample.pdf")
        root_override = patch.dict("os.environ", {"RESUME_HOME": str(self.root.resolve())})
        root_override.start()
        self.addCleanup(root_override.stop)

    def test_named_contacts_print_their_labels_and_link_only_to_the_chosen_destinations(self):
        line = (r"alex@example.test | Northbridge | [Work \| samples](https://example.test/work_\(v2\)?a=1&b=2)"
                r" | [Call](tel:+12025550101) | [plain@example.test]() | [Archive](ftp://example.test/archive)")
        md = "Alex Example\nEngineer\n" + line + "\n## Projects\n- Prepared samples."
        for template in ("original", "studio-rail"):
            with self.subTest(template=template):
                generate_resume_pdf(md, self.out, template_id=template)
                with pdfplumber.open(self.out) as pdf:
                    page, = pdf.pages
                    text = page.extract_text()
                    self.assertIn("Work | samples", text)
                    self.assertIn("plain@example.test", text)
                    self.assertNotIn("https:", text)
                    self.assertNotIn("[Archive]", text)
                    self.assertEqual({a["uri"] for a in page.hyperlinks}, {
                        "mailto:alex@example.test", "https://example.test/work_(v2)?a=1&b=2", "tel:+12025550101"})

    def test_gallery_choices_render_their_promised_hierarchy_without_editing_the_draft(self):
        catalog = template_catalog()
        self.assertEqual(json.loads(json.dumps(catalog)), catalog)
        by_id = {row["id"]: row for row in catalog}
        doc = ResumeDocument.parse(SAMPLE)
        draft = doc.to_text()
        for template in LEADS:
            with self.subTest(template=template):
                row = by_id[template]
                self.assertEqual(get_template(template), row)
                self.assertEqual(row["columns"], 1)
                self.assertTrue(all(row[key] for key in ("name", "description", "best_for", "lead")))
                self.assertIn(row["source"], {"local", "mit", "harvard", "yale", "careeronestop"})
                self.assertEqual(doc.to_pdf(self.out, template_id=template), self.out)
                with pdfplumber.open(self.out) as pdf:
                    text = _text(pdf)
                    uris = {link["uri"] for page in pdf.pages for link in page.hyperlinks}
                    fonts = [word["fontname"] for page in pdf.pages
                             for word in page.extract_words(extra_attrs=["fontname"]) if word["text"] == "42%"]
                self.assertIn("mailto:alex@example.test", uris)
                self.assertIn("https://example.test/maps?id=42&view=full", uris)
                self.assertTrue(fonts and all("Bold" in font for font in fonts))
                lines = text.casefold().splitlines()
                headings = [title for line in lines for title in BLOCKS if line == title.casefold()]
                self.assertCountEqual(headings, BLOCKS.keys())
                self.assertEqual(tuple(headings[:2]), LEADS[template])
                self.assertLess(headings.index("Field Notes"), headings.index("Colophon"))
                self.assertLess(headings.index("Selected Projects"), headings.index("Technical Projects"))
                self.assertLess(text.index("Indexed the records."), text.index("Archived the index."))
                self.assertIn("An independent laboratory", text)
                if template != DEFAULT_TEMPLATE:
                    self.assertIn("Northbridge", text)
                self.assertEqual(doc.to_text(), draft)

    def test_layouts_differ_in_geometry_or_type_even_without_any_recognised_sections(self):
        sparse = HEADER + "\n\n## Notebook\n### Clerk, Studio (2021 - 2022)\n- Recorded sample findings."
        signatures = {}
        for template in LEADS:
            generate_resume_pdf(sparse, self.out, template_id=template)
            with pdfplumber.open(self.out) as pdf:
                page, = pdf.pages
                words = {w["text"].lower(): w for w in page.extract_words(extra_attrs=["fontname", "size"])}
                signature = tuple((w["fontname"], round(w["size"], 1), round(w["x0"]), round(w["top"]))
                                  for w in (words[name] for name in ("alex", "notebook", "recorded")))
            self.assertNotIn(signature, signatures, f"{template} looks like {signatures.get(signature)}")
            signatures[signature] = template

    def test_omitting_template_keeps_the_original_page_content_and_geometry(self):
        def drawing(**kwargs):
            generate_resume_pdf(SAMPLE, self.out, max_pages=2, **kwargs)
            with pdfplumber.open(self.out) as pdf:
                return [(page.chars, page.lines, page.extract_text()) for page in pdf.pages]

        implicit = drawing()
        self.assertEqual(implicit, drawing(template_id="original"))
        self.assertIn("FIELD NOTES", implicit[0][-1])

    def test_short_endings_reflow_without_extra_lines_or_loss_of_emphasis(self):
        md = HEADER + "\n## Experience\n" + "\n".join(
            f"- Record{i} " + "sample " * i + "**final result**." for i in range(10, 31))
        for key in ("original", "margin-notes"):
            layouts = []
            for balance in (False, True):
                generate_resume_pdf(md, self.out, template_id=key, typography=Typography(body_pt=10, margin_mm=12, balance=balance))
                with pdfplumber.open(self.out) as pdf:
                    lines = _text(pdf).splitlines()
                    layouts.append(lines)
                    bold = [w["fontname"] for p in pdf.pages for w in p.extract_words(extra_attrs=["fontname"])
                            if w["text"].rstrip(".") == "result"]
                self.assertEqual(len(bold), 21)
                self.assertTrue(all("Bold" in face for face in bold))
            before, after = layouts
            tails = {"result.", "final result."}
            self.assertTrue(tails.intersection(before), key)
            self.assertFalse(tails.intersection(after), key)
            self.assertEqual(len(before), len(after))
            self.assertEqual(" ".join(before).split(), " ".join(after).split())

    def test_size_margin_and_leading_are_real_pdf_geometry_in_both_layout_paths(self):
        from reportlab.lib.units import mm

        md = HEADER + "\n## Experience\n- Firstmarker " + "sample " * 34 + "lastword."
        for key in ("original", "chronological"):
            generate_resume_pdf(md, self.out, max_pages=1, template_id=key,
                                typography=Typography(body_pt=11, margin_mm=18, line_height=1.5))
            with pdfplumber.open(self.out) as pdf:
                page = pdf.pages[0]
                words = page.extract_words(extra_attrs=["size"])
                first = next(w for w in words if w["text"] == "Firstmarker")
                next_line = next(w for w in words if w["text"] == "sample" and w["top"] > first["top"] + 3)
                section = next(w for w in words if w["text"].lower() == "experience")
            self.assertAlmostEqual(first["size"], 11, places=1)
            self.assertAlmostEqual(next_line["top"] - first["top"], 16.5, places=1)
            self.assertAlmostEqual(section["x0"], 18 * mm, delta=0.1)

    def test_role_and_project_names_share_a_size_but_descriptions_stay_at_body_size(self):
        md = (HEADER + "\n## Experience\n### Engineer, Sample Lab (2022 - Present)\n"
              "#### Atlas | Field maps\n- Mapped routes.\n#### Harbor\n- Checked soundings.\n"
              "## Projects\n### Beacon | Python\n- Indexed maps.\n### Wayfinder\n- Printed labels.")
        for key, body_pt in (("original", None), ("original", 11), ("chronological", None), ("studio-rail", 10)):
            with self.subTest(template=key, body_pt=body_pt):
                generate_resume_pdf(md, self.out, template_id=key, typography=Typography(body_pt=body_pt))
                with pdfplumber.open(self.out) as pdf:
                    page, = pdf.pages
                    words = {w["text"].lower().rstrip(","): w for w in
                             page.extract_words(extra_attrs=["fontname", "size"])}
                body = words["mapped"]["size"]
                title = words["engineer"]["size"]
                self.assertLess(body, title)
                self.assertLess(title, words["experience"]["size"])
                for label in ("engineer", "atlas", "harbor", "beacon", "wayfinder"):
                    self.assertAlmostEqual(words[label]["size"], title)
                    self.assertIn("Bold", words[label]["fontname"])
                for detail in ("field", "python"):
                    self.assertAlmostEqual(words[detail]["size"], body)
                    self.assertRegex(words[detail]["fontname"], "Italic|Oblique")

    def test_projects_stay_inside_the_role_and_emphasis_survives_pdf_and_tex(self):
        import zipfile
        from src.resume.latex_source import source_kit

        md = (HEADER + "\n## Experience\n### Engineer, Example (2020 - Present | Northbridge)\n"
              "#### Atlas | Working maps\n- Printed *archival* maps and **bold *legends***.\n"
              "#### Dormant\n<!-- workshop:off Private note. -->\n"
              "#### Index | Search tooling\n- Found *records* by name.\n"
              "### Intern, Past Lab (2019 - 2020)\n#### Parked\n<!-- workshop:off Not for this role. -->\n"
              "## Education\n### Science, Hill College (2017 - 2020)")
        for key in ("original", "technical", "margin-notes"):
            generate_resume_pdf(md, self.out, template_id=key)
            with pdfplumber.open(self.out) as pdf:
                words = [w for p in pdf.pages for w in p.extract_words(use_text_flow=True, extra_attrs=["fontname"])]
                text = " ".join(w["text"] for w in words)
                self.assertIn("mailto:alex@example.test", {a["uri"] for p in pdf.pages for a in p.hyperlinks})
            for value in ("####", "*", "Dormant", "Parked", "Private note", "Past Lab"):
                self.assertNotIn(value, text)
            tokens = [w["text"] for w in words]
            self.assertLess(tokens.index("Atlas"), tokens.index("Printed"))
            self.assertLess(tokens.index("Printed"), tokens.index("Index"))
            self.assertLess(tokens.index("Index"), tokens.index("Found"))
            by_word = {w["text"]: w for w in words}
            self.assertGreater(by_word["Printed"]["x0"], by_word["Atlas"]["x0"])
            self.assertRegex(by_word["archival"]["fontname"], "Oblique|Italic")
            self.assertRegex(by_word["legends"]["fontname"], "Oblique|Italic")
            self.assertIn("Bold", by_word["bold"]["fontname"])
        with zipfile.ZipFile(io.BytesIO(source_kit(md, "original"))) as kit:
            tex = kit.read("resume-content.tex").decode()
        self.assertIn(r"\subsubsection*{Atlas | Working maps}", tex)
        self.assertIn(r"\textit{archival}", tex)
        self.assertIn(r"\textbf{\textit{legends}}", tex)
        self.assertNotIn("Dormant", tex)

    def test_builtin_columns_use_disjoint_regions_but_emit_the_main_story_first(self):
        catalog = {row["id"]: row for row in template_catalog()}
        for key, (primary, aside, side, share) in RAILS.items():
            with self.subTest(template=key):
                self.assertEqual((catalog[key]["source"], catalog[key]["columns"]), ("local", 2))
                generate_resume_pdf(COLUMN_SAMPLE, self.out, template_id=key)
                with pdfplumber.open(self.out) as pdf:
                    page, = pdf.pages
                    divider, = [line for line in page.lines if line["x0"] == line["x1"]]
                    split = divider["x0"]
                    left = page.crop((0, divider["top"], split, page.height)).extract_text()
                    right = page.crop((split, divider["top"], page.width, page.height)).extract_text()
                    words = page.extract_words(use_text_flow=True, extra_attrs=["fontname"])
                    by_word = {w["text"]: w for w in words}
                    share_on_page = (split if side == "left" else page.width - split) / page.width
                main, rail = (right, left) if side == "left" else (left, right)
                self.assertAlmostEqual(share_on_page, share, delta=0.05)
                self.assertAlmostEqual(by_word[primary]["top"], by_word[aside]["top"], delta=1)
                self.assertLess(by_word["Alex"]["bottom"], divider["top"])
                self.assertIn("Bold", by_word["Kitmark"]["fontname"])
                self.assertEqual(main.splitlines()[0], primary)
                self.assertEqual(rail.splitlines()[0], aside)
                self.assertIn("Schoolmark", rail)
                self.assertIn("Workmark", main)
                self.assertIn("Projectmark", main)
                self.assertEqual(main.count("Field Notes"), 2)
                self.assertLess(main.index("Firstnote"), main.index("Lastnote"))
                for marker in ("Labmark", "Papermark"):
                    self.assertIn(marker, rail if key == "research-spread" else main)
                stream = [w["text"] for w in words]
                self.assertLess(stream.index("Lastnote"), stream.index(aside))

    def test_each_region_continues_on_its_own_pages_including_when_its_neighbour_is_missing(self):
        for key, main_count, rail_count in (("margin-notes", 1500, 900), ("studio-rail", 55, 800),
                                            ("studio-rail", 0, 580), ("research-spread", 1400, 0)):
            with self.subTest(template=key, main=main_count, rail=rail_count):
                primary = [f"P{i:04d}" for i in range(main_count)]
                aside = [f"R{i:04d}" for i in range(rail_count)]
                md = HEADER
                if primary:
                    md += "\n## Experience\n- " + " ".join(primary)
                if aside:
                    md += "\n## Skills\nTools: " + " ".join(aside)
                generate_resume_pdf(md, self.out, max_pages=1, template_id=key)
                stream = []
                with pdfplumber.open(self.out) as pdf:
                    self.assertGreater(len(pdf.pages), 1)
                    for page in pdf.pages:
                        words = page.extract_words(use_text_flow=True)
                        tokens = [w["text"] for w in words]
                        self.assertTrue(any(t[1:].isdigit() for t in tokens), "empty continuation page")
                        main_words = [w for w in words if w["text"].startswith("P") and w["text"][1:].isdigit()]
                        rail_words = [w for w in words if w["text"].startswith("R") and w["text"][1:].isdigit()]
                        if main_words and rail_words:
                            self.assertLess(tokens.index(main_words[-1]["text"]), tokens.index(rail_words[0]["text"]))
                            lhs, rhs = (rail_words, main_words) if key == "studio-rail" else (main_words, rail_words)
                            self.assertLess(max(w["x1"] for w in lhs), min(w["x0"] for w in rhs))
                        self.assertTrue(all(0 <= c["x0"] <= c["x1"] <= page.width
                                            and 0 <= c["top"] <= c["bottom"] <= page.height for c in page.chars))
                        self.assertGreaterEqual(min(c["size"] for c in page.chars), 9)
                        stream.extend(tokens)
                self.assertEqual(stream.count("Alex"), 1)
                self.assertEqual([w for w in stream if w.startswith("P") and w[1:].isdigit()], primary)
                self.assertEqual([w for w in stream if w.startswith("R") and w[1:].isdigit()], aside)

    def test_an_unregistered_recipe_controls_placement_and_custom_lookup_is_lazy(self):
        base = get_format("graduate")
        recipe = replace(base, id="preview-only", source="custom", priority=("projects", "skills", "education"),
                         layout=replace(base.layout, rail="left", rail_sections=("projects", "education"),
                                        rail_share=0.42))
        with self.assertRaises(ValueError):
            get_format(recipe.id)
        render_format_pdf(COLUMN_SAMPLE, self.out, recipe, max_pages=1)
        with pdfplumber.open(self.out) as pdf:
            page, = pdf.pages
            words = {w["text"]: w for w in page.extract_words(use_text_flow=True)}
            divider, = [line["x0"] for line in page.lines if line["x0"] == line["x1"]]
            self.assertAlmostEqual((words["Alex"]["x0"] + words["Example"]["x1"]) / 2, page.width / 2, delta=1)
            self.assertAlmostEqual(divider / page.width, 0.42, delta=0.04)
            self.assertLess(words["Schoolmark"]["x1"], divider)
            self.assertLess(words["Projectmark"]["x1"], divider)
            self.assertGreater(words["Kitmark"]["x0"], divider)
        stored = replace(recipe, id="custom-012345abcdef")
        with (patch("src.resume.custom_templates.list_custom_formats", return_value=[stored]),
              patch("src.resume.custom_templates.load_custom_format", return_value=stored) as load):
            self.assertIn(stored.metadata(), template_catalog())
            for invalid in ("custom-012345abcde", "custom-012345ABCDEF", "../" + stored.id):
                with self.assertRaises(ValueError):
                    get_template(invalid)
            load.assert_not_called()
            self.assertEqual(get_template(stored.id), stored.metadata())
            load.assert_called_once_with(stored.id)

    def test_unknown_or_non_string_ids_fail_before_creating_an_output(self):
        target = self.root / "not-created" / "resume.pdf"
        for bad in (None, True, 3, [], {}, "", "Original", "../portfolio"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    get_template(bad)
                with self.assertRaises(ValueError):
                    generate_resume_pdf(SAMPLE, str(target), template_id=bad)
        self.assertFalse(target.parent.exists())

    def test_repeated_sections_and_long_skill_rows_flow_instead_of_truncating(self):
        md = ("## Lab Notes\n### Beacon | Equipment\n*An entry descriptor*\n- First notebook.\n"
              "## Skills\nTools: " + "verified " * 1450 + "lastTool\n"
              "## Lab Notes\n- Second notebook.")
        generate_resume_pdf(md, self.out, max_pages=1, template_id="technical")
        with pdfplumber.open(self.out) as pdf:
            self.assertGreater(len(pdf.pages), 1)
            text = _text(pdf)
            self.assertGreaterEqual(min(c["size"] for p in pdf.pages for c in p.chars), 9)
        self.assertEqual(text.count("verified"), 1450)
        self.assertLess(text.index("lastTool"), text.index("Lab Notes"))
        self.assertEqual(text.count("Lab Notes"), 2)
        self.assertIn("An entry descriptor", text)
        self.assertLess(text.index("First notebook."), text.index("Second notebook."))

    def test_document_preserves_extra_header_lines_and_reads_current_entries_in_repeated_blocks(self):
        doc = ResumeDocument.parse(HEADER + "\nA second contact line.\n## Notebook\n- Superseded.\n"
                                   "## Fieldwork\n- Recorded a visit.\n## Notebook\n- An appendix.")
        doc.update_section("Notebook", ["- Corrected figure.", "- An appendix.", "- Added record."])
        doc.to_pdf(self.out, template_id="portfolio")
        with pdfplumber.open(self.out) as pdf:
            text = _text(pdf)
        self.assertIn("A second contact line.", text)
        self.assertNotIn("Superseded", text)
        self.assertEqual(text.count("Notebook"), 2)
        facts = ["Corrected figure.", "Recorded a visit.", "An appendix.", "Added record."]
        self.assertEqual(sorted(facts, key=text.index), facts)

    def test_selected_cli_format_obeys_truthfulness_and_page_limits(self):
        source = self.root / "fiction.md"
        text = (HEADER + "\n## Skills\nTools: Unverified\n## Log\n" + "- An observation.\n" * 100
                + "## Skills\nTools: Verified\n")
        source.write_text(text, encoding="utf-8")
        args = ["build_flavor", str(source), "-o", self.out, "--template", "technical",
                "--max-pages", "1", "--fit-pages", "1"]
        log = io.StringIO()
        with (patch.object(build_flavor, "get_project_root", return_value=self.root),
              patch.object(build_flavor, "load_profile", return_value=SimpleNamespace(skills=["Verified"])),
              redirect_stdout(log)):
            with patch.object(sys, "argv", args):
                self.assertEqual(build_flavor.main(), 1)
                self.assertFalse(Path(self.out).exists())
            with patch.object(sys, "argv", [*args, "--force"]):
                self.assertEqual(build_flavor.main(), 1)
        self.assertIn("blocking skill flag", log.getvalue())
        self.assertIn("exceeds 1 page", log.getvalue())
        with pdfplumber.open(self.out) as pdf:
            rendered = _text(pdf)
            self.assertLess(rendered.index("Skills"), rendered.index("Log"))
            self.assertEqual(rendered.splitlines().count("Skills"), 2)
            self.assertEqual(rendered.count("An observation."), 100)
        self.assertEqual(source.read_text(encoding="utf-8"), text)
