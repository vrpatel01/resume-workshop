"""Unit tests for the resume engine (src/resume/) -- previously zero coverage."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.resume.updater import ResumeDocument
from src.resume.parser import extract_skills, find_resume_file
from src.resume import positioning as P
from src.resume import build_flavor


SAMPLE_MD = """\
Ada Example
Software Engineer
me@example.com | +91 0000000000 | City, Country | linkedin.com/in/x

## Summary
A summary line.

## Technical Skills
Languages: Python, Docker
Cloud: AWS (EC2, ECR), Azure (ACR, AD)
Certifications & Courses: Some Cert (Vendor, 2024)

## Professional Experience
### Engineer, Acme (October 2023 - Present | City, Country)
- Cut latency by 40% for 3 services.

## Projects
- Widget: built a thing with 5 modules.

## Education
### B.Tech in CS, Some University, City (2019 - 2023)
"""

PROFILE_SKILLS = ["Python", "Docker", "AWS", "Azure", "FastAPI"]

MASTER_SOURCE_TEXT = "Cut latency by 40% for 3 services. Widget has 5 modules."


class TestResumeDocument(unittest.TestCase):
    def test_parse_round_trip_header_and_sections(self):
        doc = ResumeDocument.parse(SAMPLE_MD)
        self.assertEqual(doc.name, "Ada Example")
        self.assertEqual(doc.title, "Software Engineer")
        self.assertIn("Summary", doc.sections)
        self.assertIn("Technical Skills", doc.sections)
        self.assertIn("Professional Experience", doc.sections)

    def test_resolve_is_case_insensitive(self):
        doc = ResumeDocument.parse(SAMPLE_MD)
        self.assertEqual(doc._resolve("technical skills"), "Technical Skills")
        self.assertIsNone(doc._resolve("Nonexistent Section"))

    def test_update_bullets_replaces_only_bullet_lines(self):
        doc = ResumeDocument.parse(SAMPLE_MD)
        doc.update_bullets("Projects", ["New bullet one.", "New bullet two."])
        self.assertEqual(doc.sections["Projects"], ["- New bullet one.", "- New bullet two."])

    def test_reorder_skills_replaces_section_with_single_line(self):
        doc = ResumeDocument.parse(SAMPLE_MD)
        doc.reorder_skills(["Python", "FastAPI"])
        self.assertEqual(doc.sections["Skills"], ["Python, FastAPI"])

    def test_to_text_to_pdf_round_trip_produces_readable_pdf(self):
        doc = ResumeDocument.parse(SAMPLE_MD)
        with tempfile.TemporaryDirectory() as tmpdir:
            out = str(Path(tmpdir) / "out.pdf")
            doc.to_pdf(out)
            self.assertTrue(Path(out).exists())
            import pdfplumber
            with pdfplumber.open(out) as pdf:
                text = pdf.pages[0].extract_text() or ""
            self.assertIn("Ada Example", text)

    def test_pdf_styles_role_dates_skills_and_bold_bullet_text(self):
        import pdfplumber

        doc = ResumeDocument.parse(SAMPLE_MD.replace(
            "- Cut latency", "- **Cut latency**"))
        with tempfile.TemporaryDirectory() as tmpdir:
            out = str(Path(tmpdir) / "styled.pdf")
            doc.to_pdf(out)
            with pdfplumber.open(out) as pdf:
                self.assertEqual(len(pdf.pages), 1)
                page = pdf.pages[0]
                text = page.extract_text() or ""
                words = page.extract_words(extra_attrs=["fontname"])

        self.assertIn("Acme | City, Country", text)
        self.assertIn("Languages:", text)
        title = next(word for word in words if word["text"] == "Engineer")
        date = next(word for word in words if word["text"] == "October")
        bold_bullet = next(word for word in words if word["text"] == "Cut")
        italic_company = next(word for word in words if word["text"] == "Acme")
        self.assertGreater(date["x0"], title["x0"])
        self.assertIn("Bold", bold_bullet["fontname"])
        self.assertIn("Oblique", italic_company["fontname"])


class TestPdfStyle(unittest.TestCase):
    SAMPLE = SAMPLE_MD.replace("### Engineer, Acme (October 2023 - Present | City, Country)",
                               "### Engineer, Acme (October 2023 - Present | City, Country)\n*A SaaS platform for deals*")

    def _words(self, md, **kw):
        import pdfplumber
        with tempfile.TemporaryDirectory() as tmpdir:
            out = str(Path(tmpdir) / "o.pdf")
            ResumeDocument.parse(md).to_pdf(out, **kw)
            with pdfplumber.open(out) as pdf:
                return len(pdf.pages), (pdf.pages[0].extract_text() or ""), pdf.pages[0].extract_words(extra_attrs=["fontname", "size"])

    def test_descriptor_line_joins_the_employer_line_and_drops_the_place(self):
        _, text, _ = self._words(self.SAMPLE)
        self.assertIn("Acme | A SaaS platform for deals", text)
        self.assertNotIn("Acme | City", text)  # the place is in the contact line, not repeated here
        self.assertNotIn("*A SaaS", text)

    def test_project_header_is_bold_name_and_italic_stack_not_a_date(self):
        md = SAMPLE_MD.replace("## Projects\n- Widget: built a thing with 5 modules.",
                               "## Projects\n### Widget | Kotlin, Room (private)\n- Built a thing with 5 modules.")
        _, _, words = self._words(md)
        name = next(w for w in words if w["text"] == "Widget")
        stack = next(w for w in words if w["text"] == "Kotlin,")
        self.assertIn("Bold", name["fontname"])
        self.assertIn("Oblique", stack["fontname"])
        self.assertLess(stack["x0"], 300)  # not pushed to the right edge like a date

    def test_fitting_shrinks_type_but_never_below_nine_points(self):
        bullets = "\n".join(f"- Bullet {n} " + "word " * 34 for n in range(1, 90))
        md = SAMPLE_MD.replace("- Cut latency by 40% for 3 services.", bullets)
        pages, _, words = self._words(md, max_pages=1)
        self.assertGreater(pages, 1)  # it cannot fit, so it keeps the smallest attempt
        body = [w["size"] for w in words if w["size"] < 11 and w["text"] not in ("Ada", "Example")]
        self.assertTrue(body and min(body) >= 8.95, sorted(set(round(s, 2) for s in body)))
        self.assertLess(min(body), 9.5)  # and it did shrink


class TestParser(unittest.TestCase):
    def test_extract_skills_finds_known_tokens(self):
        found = extract_skills("I used Python and Docker on AWS.")
        self.assertIn("Python", found)
        self.assertIn("Docker", found)
        self.assertIn("AWS", found)

    def test_extract_skills_ignores_unknown_terms(self):
        found = extract_skills("I used Frobnicator and Wibble.")
        self.assertEqual(found, [])

    def test_find_resume_file_returns_none_when_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            self.assertIsNone(find_resume_file(tmpdir))

    def test_find_resume_file_finds_pdf(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "resume.pdf").write_bytes(b"%PDF-1.4 fake")
            found = find_resume_file(tmpdir)
            self.assertTrue(found.endswith("resume.pdf"))


class TestVerifyTruthful(unittest.TestCase):
    def test_no_false_positive_on_parenthetical_groups(self):
        doc = ResumeDocument.parse(SAMPLE_MD)
        flags = P.verify_truthful(doc, PROFILE_SKILLS)
        self.assertNotIn("AWS (EC2", flags)
        self.assertNotIn("ECR)", flags)

    def test_no_false_positive_on_certifications_line(self):
        doc = ResumeDocument.parse(SAMPLE_MD)
        flags = P.verify_truthful(doc, PROFILE_SKILLS)
        self.assertFalse(any("Cert" in f for f in flags))

    def test_flags_genuinely_unevidenced_bare_skill(self):
        doc = ResumeDocument.parse(SAMPLE_MD.replace(
            "Languages: Python, Docker", "Languages: Python, Docker, COBOL"))
        flags = P.verify_truthful(doc, PROFILE_SKILLS)
        self.assertIn("COBOL", flags)

    def test_printed_emphasis_does_not_change_skill_verification(self):
        doc = ResumeDocument.parse(SAMPLE_MD.replace("Languages: Python, Docker", "Languages: *Python*, **Docker**, ***COBOL***"))
        self.assertEqual(P.verify_truthful(doc, PROFILE_SKILLS), ["COBOL"])

    def test_no_flags_when_skills_section_absent(self):
        doc = ResumeDocument()
        doc.sections["Summary"] = ["text"]
        self.assertEqual(P.verify_truthful(doc, PROFILE_SKILLS), [])


class TestIsBlockingFlag(unittest.TestCase):
    def test_bare_single_word_is_blocking(self):
        self.assertTrue(P.is_blocking_flag("COBOL"))
        self.assertTrue(P.is_blocking_flag("SQL"))

    def test_multiword_phrase_is_not_blocking(self):
        self.assertFalse(P.is_blocking_flag("JWT session design"))
        self.assertFalse(P.is_blocking_flag("Azure DevOps CI/CD"))


class TestCheckMetricsTraceable(unittest.TestCase):
    def test_flags_fabricated_number_not_in_source(self):
        doc = ResumeDocument.parse(SAMPLE_MD.replace("Cut latency by 40%", "Cut latency by 99%"))
        unverified = P.check_metrics_traceable(doc, MASTER_SOURCE_TEXT)
        self.assertIn("99%", unverified)

    def test_does_not_flag_number_present_in_source(self):
        doc = ResumeDocument.parse(SAMPLE_MD)
        unverified = P.check_metrics_traceable(doc, MASTER_SOURCE_TEXT)
        self.assertNotIn("40%", unverified)

    def test_ignores_bare_years(self):
        doc = ResumeDocument.parse(SAMPLE_MD)
        unverified = P.check_metrics_traceable(doc, MASTER_SOURCE_TEXT)
        self.assertNotIn("2023", unverified)


class TestSaveVariant(unittest.TestCase):
    class _FakeOpportunity:
        id = 1
        company = "Acme Corp"
        role_title = "Backend Engineer"

    class _FakeDB:
        def __init__(self):
            self.linked = None

        def set_resume_variant(self, opp_id, path):
            self.linked = (opp_id, path)

    @patch("src.config_loader.load_profile")
    def test_raises_on_blocking_flag(self, mock_load_profile):
        mock_load_profile.return_value.skills = PROFILE_SKILLS
        doc = ResumeDocument.parse(SAMPLE_MD.replace(
            "Languages: Python, Docker", "Languages: Python, Docker, COBOL"))
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(P.TruthfulnessError):
                P.save_variant(doc, self._FakeOpportunity(), output_dir=tmpdir)

    @patch("src.config_loader.load_profile")
    def test_force_bypasses_block_and_still_saves(self, mock_load_profile):
        mock_load_profile.return_value.skills = PROFILE_SKILLS
        doc = ResumeDocument.parse(SAMPLE_MD.replace(
            "Languages: Python, Docker", "Languages: Python, Docker, COBOL"))
        db = self._FakeDB()
        with tempfile.TemporaryDirectory() as tmpdir:
            out = P.save_variant(doc, self._FakeOpportunity(), output_dir=tmpdir, db=db, force=True)
            self.assertTrue(Path(out).exists())
            self.assertEqual(db.linked, (1, out))

    @patch("src.config_loader.get_project_root")
    @patch("src.config_loader.load_profile")
    def test_clean_doc_saves_and_links_without_force(self, mock_load_profile, mock_root):
        mock_load_profile.return_value.skills = PROFILE_SKILLS
        doc = ResumeDocument.parse(SAMPLE_MD)
        db = self._FakeDB()
        with tempfile.TemporaryDirectory() as tmpdir:
            # An empty project root: this test is about skills, not identity drift against the real
            # MASTER_SOURCE.md (that has its own tests in test_drift.py).
            mock_root.return_value = Path(tmpdir)
            out = P.save_variant(doc, self._FakeOpportunity(), output_dir=tmpdir, db=db)
            self.assertTrue(Path(out).exists())
            self.assertEqual(db.linked, (1, out))


class TestDefaultMaxPages(unittest.TestCase):
    @patch("src.resume.build_flavor.load_profile")
    def test_junior_profile_defaults_to_one_page(self, mock_load_profile):
        mock_load_profile.return_value.years_of_experience = 3
        self.assertEqual(build_flavor._default_max_pages(), 1)

    @patch("src.resume.build_flavor.load_profile")
    def test_senior_profile_defaults_to_two_pages(self, mock_load_profile):
        mock_load_profile.return_value.years_of_experience = 8
        self.assertEqual(build_flavor._default_max_pages(), 2)

    @patch("src.resume.build_flavor.load_profile")
    def test_exactly_at_threshold_stays_one_page(self, mock_load_profile):
        mock_load_profile.return_value.years_of_experience = 5
        self.assertEqual(build_flavor._default_max_pages(), 1)


if __name__ == "__main__":
    unittest.main()
