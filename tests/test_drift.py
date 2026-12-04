"""Drift checks: employer/title/date identity, qualifier drift, unsourced bullets, JD-imported skills."""

import unittest
from pathlib import Path

from src.resume import drift
from src.resume.updater import ResumeDocument

ROOT = Path(__file__).resolve().parent.parent

MASTER = """
## 4. Experience

### 4.1 Acme Corp — Software Developer | Pune | Oct 2023 – Present

- **AC-1:** Built the billing API in Python and FastAPI, cutting invoice errors by half.
- **AC-2:** Supported deployments across 13 environments with Docker and Azure DevOps pipelines.
- **AC-3:** Contributed to the incident rotation and fixed three production bugs in the auth service.

### 4.2 Widgets Ltd — Python Developer (internship) | Pune | Jun 2022 – Aug 2022

- **WL-1:** Merged development into production with minimal downtime.
- **WL-2:** Supported and mentored fellow interns.

## 6. Education

B.Tech in Computer Science, Example Institute of Technology, Pune (August 2019 – May 2023)
"""


def flavor(exp_lines, summary="", edu="### B.Tech in Computer Science, Example Institute of Technology, Pune (August 2019 – May 2023)"):
    parts = ["Ada Example", "Software Engineer", "x@example.com | Pune", ""]
    if summary:
        parts += ["## Summary", summary, ""]
    parts += ["## Professional Experience", *exp_lines, "", "## Education", edu]
    return ResumeDocument.parse("\n".join(parts))


GOOD_ACME = "### Software Developer, Acme Corp (October 2023 – Present | Pune, India)"
GOOD_INTERN = "### Python Developer (Intern), Widgets Ltd (June 2022 – August 2022)"


class TestIdentity(unittest.TestCase):
    def kinds(self, doc):
        return [f.detail for f in drift.check_identity(doc, MASTER)]

    def test_matching_headings_pass_including_month_spellings(self):
        self.assertEqual(self.kinds(flavor([GOOD_ACME, GOOD_INTERN])), [])

    def test_engineer_and_developer_are_interchangeable(self):
        self.assertEqual(self.kinds(flavor(["### Software Engineer, Acme Corp (Oct 2023 – Present)"])), [])

    def test_title_may_generalise_but_not_inflate(self):
        self.assertEqual(self.kinds(flavor(["### Software Developer (Intern), Widgets Ltd (June 2022 – August 2022)"])), [])
        bad = self.kinds(flavor(["### Senior Software Developer, Acme Corp (October 2023 – Present)"]))
        self.assertTrue(any("senior" in d for d in bad), bad)
        lead = self.kinds(flavor(["### Lead Developer, Acme Corp (October 2023 – Present)"]))
        self.assertTrue(any("lead" in d for d in lead), lead)

    def test_dropping_internship_status_is_flagged(self):
        bad = self.kinds(flavor(["### Python Developer, Widgets Ltd (June 2022 – August 2022)"]))
        self.assertTrue(any("internship" in d for d in bad), bad)

    def test_wrong_start_date_is_flagged(self):
        bad = self.kinds(flavor(["### Software Developer, Acme Corp (July 2023 – Present)"]))
        self.assertTrue(any("dates" in d for d in bad), bad)

    def test_stretched_end_date_is_flagged(self):
        bad = self.kinds(flavor([GOOD_INTERN.replace("August 2022", "December 2022")]))
        self.assertTrue(any("dates" in d for d in bad), bad)

    def test_unknown_employer_is_flagged(self):
        bad = self.kinds(flavor(["### Software Developer, Globex (October 2023 – Present)"]))
        self.assertTrue(any("employer" in d for d in bad), bad)

    def test_education_institution_and_dates_are_checked(self):
        self.assertTrue(any("institution" in d for d in self.kinds(
            flavor([GOOD_ACME], edu="### B.Tech, Famous University, Pune (August 2019 – May 2023)"))))
        self.assertTrue(any("date" in d for d in self.kinds(
            flavor([GOOD_ACME], edu="### B.Tech in Computer Science, Example Institute of Technology, Pune (August 2018 – May 2023)"))))

    def test_identity_flags_are_blocking(self):
        (f,) = drift.check_identity(flavor(["### Software Developer, Globex (October 2023 – Present)"]), MASTER)
        self.assertTrue(f.blocking)


class TestClaims(unittest.TestCase):
    def flags(self, bullets, **kw):
        return drift.check_claims(flavor([GOOD_ACME, *[f"- {b}" for b in bullets]]), MASTER, **kw)

    def test_faithful_paraphrase_is_clean(self):
        self.assertEqual(self.flags(["Built the billing API in Python and FastAPI, halving invoice errors."]), [])

    def test_ownership_upgrade_is_flagged(self):
        fl = self.flags(["Led the billing API in Python and FastAPI, cutting invoice errors by half."])
        self.assertTrue(any(f.kind == "qualifier" and "'led'" in f.detail for f in fl), fl)

    def test_scope_inflation_is_flagged(self):
        fl = self.flags(["Built the billing API in Python and FastAPI platform-wide, cutting invoice errors by half."])
        self.assertTrue(any("platform-wide" in f.detail for f in fl), fl)

    def test_creation_verb_over_a_hedged_source_is_flagged(self):
        fl = self.flags(["Delivered the incident rotation and fixed three production bugs in the auth service."])
        self.assertTrue(any("hedges" in f.detail for f in fl), fl)

    def test_managed_for_merged_is_flagged_like_the_real_finding(self):
        doc = flavor([GOOD_INTERN, "- Managed development to production merges with minimal downtime."])
        fl = drift.check_claims(doc, MASTER)
        self.assertTrue(any("'managed'" in f.detail for f in fl), fl)

    def test_qualifier_present_in_the_source_is_fine(self):
        master = MASTER + "\n- **AC-9:** Led the billing API migration in Python and FastAPI with two engineers.\n"
        doc = flavor([GOOD_ACME, "- Led the billing API migration in Python and FastAPI with two engineers."])
        self.assertEqual(drift.check_claims(doc, master), [])

    def test_unrelated_bullet_is_unsourced(self):
        fl = self.flags(["Trained neural networks on satellite imagery for crop yield forecasting."])
        self.assertEqual([f.kind for f in fl], ["unsourced"])

    def test_library_variants_count_as_sources(self):
        text = "Trained neural networks on satellite imagery for crop yield forecasting."
        self.assertEqual(self.flags([text], library_texts=[text]), [])

    def test_end_to_end_spellings_match(self):
        master = MASTER + "\n- **AC-9:** Owned the billing API end-to-end in Python and FastAPI.\n"
        doc = flavor([GOOD_ACME, "- Owned the billing API end to end in Python and FastAPI."])
        self.assertEqual(drift.check_claims(doc, master), [])

    def test_summary_sentences_are_checked_too(self):
        doc = flavor([GOOD_ACME], summary="Engineer who architected the entire billing API in Python and FastAPI, cutting invoice errors by half.")
        fl = drift.check_claims(doc, MASTER)
        self.assertTrue(any(f.kind == "qualifier" for f in fl), fl)

    def test_short_fragments_are_skipped(self):
        self.assertEqual(self.flags(["Python, FastAPI."]), [])


class TestJdImport(unittest.TestCase):
    def test_flags_jd_skills_the_resume_claims_but_the_source_never_mentions(self):
        doc = flavor([GOOD_ACME, "- Built the billing API in Python and FastAPI using Kubernetes."])
        fl = drift.check_jd_import(doc, MASTER, "We need Python, FastAPI and Kubernetes experience.")
        self.assertEqual([f.text for f in fl], ["kubernetes"])

    def test_skills_in_the_source_or_absent_from_the_resume_are_fine(self):
        doc = flavor([GOOD_ACME, "- Built the billing API in Python and FastAPI."])
        self.assertEqual(drift.check_jd_import(doc, MASTER, "Python, FastAPI, Kubernetes, Terraform"), [])


class TestCheckAll(unittest.TestCase):
    def test_default_blocks_only_identity_and_strict_blocks_the_rest(self):
        doc = flavor([GOOD_ACME, "- Led the billing API in Python and FastAPI, cutting invoice errors by half."])
        loose = drift.check_all(doc, MASTER)
        self.assertTrue(loose and not any(f.blocking for f in loose))
        strict = drift.check_all(doc, MASTER, strict=True)
        self.assertTrue(any(f.blocking for f in strict))


if __name__ == "__main__":
    unittest.main()
