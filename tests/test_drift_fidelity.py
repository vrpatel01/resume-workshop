"""Model-free fidelity checks on a resume: numbers must sit next to the words the source puts them with, a tool cannot appear in a role that ended before it existed, and an Experience
bullet must be a validated library variant or a source line word for word."""

import unittest

from src.resume import drift
from src.resume.updater import ResumeDocument

MASTER = """
## 4. Experience

### 4.1 Acme Corp — Software Developer | Pune | Oct 2023 – Present

- **AC-1:** Built a screening workflow that cut manual deal research from about 4 hours to 5 minutes.
- **AC-2:** Operated a 46-container platform across 13 environments and 3 AWS regions.
- **AC-3:** Grew automated test coverage from 0 to 512 tests while shipping 15 versioned releases.

### 4.2 Widgets Ltd — Python Developer (internship) | Pune | Jun 2022 – Aug 2022

- **WL-1:** Added features to a Django application and maintained its code repository.

## 6. Education

B.Tech in Computer Science, Example Institute of Technology, Pune (August 2019 – May 2023)
"""
LIBRARY = ["Cut manual deal research from about 4 hours to 5 minutes with an automated screening workflow, so analysts review rather than search."]


def resume(acme=(), intern=(), projects=(), summary=""):
    parts = ["Ada Example", "Software Engineer", "x@example.com | Pune", ""]
    if summary:
        parts += ["## Summary", summary, ""]
    parts += ["## Professional Experience", "### Software Developer, Acme Corp (October 2023 – Present | Pune, India)", *[f"- {b}" for b in acme],
              "### Python Developer (Intern), Widgets Ltd (June 2022 – August 2022)", *[f"- {b}" for b in intern], ""]
    if projects:
        parts += ["## Projects", *[f"- {b}" for b in projects], ""]
    parts += ["## Education", "### B.Tech in Computer Science, Example Institute of Technology, Pune (August 2019 – May 2023)"]
    return ResumeDocument.parse("\n".join(parts))


class TestMetricBinding(unittest.TestCase):
    def flags(self, *bullets, library=None):
        return drift.check_metric_binding(resume(acme=bullets), MASTER, library if library is not None else LIBRARY)

    def test_the_known_blind_spot_a_digit_found_elsewhere_does_not_vouch_for_a_new_claim(self):
        # "5 minutes" is in the source for deal research; a "5-stage pipeline" is a different fact that merely shares the digit
        flags = self.flags("Designed a 5-stage ingestion pipeline for the platform.")
        self.assertEqual([f.kind for f in flags], ["metric_binding"])
        self.assertIn("number 5", flags[0].detail)
        self.assertIn("different words", flags[0].detail)

    def test_a_number_with_the_words_it_has_in_the_source_passes(self):
        self.assertEqual(self.flags("Cut manual deal research from about 4 hours to 5 minutes."), [])
        self.assertEqual(self.flags("Operated a 46-container platform in 13 environments."), [])

    def test_singular_plural_and_a_hyphenated_compound_still_bind(self):
        self.assertEqual(self.flags("Shipped 15 versioned release cycles for a production platform."), [])            # releases / release
        self.assertEqual(self.flags("Maintained a 46-container platform."), [])                                       # '46-container' is the number 46 and the word container

    def test_a_number_that_is_nowhere_in_the_source_is_flagged_as_such(self):
        flags = self.flags("Reduced latency by 73% across the platform.")
        self.assertEqual(len(flags), 1)
        self.assertIn("does not appear in the source at all", flags[0].detail)

    def test_years_and_thousands_separators_are_handled(self):
        self.assertEqual(self.flags("Maintained the platform since 2024."), [])                                       # a year is dates, not a metric
        self.assertEqual(self.flags("Grew automated test coverage from 0 to 512 tests."), [])
        self.assertEqual(len(self.flags("Handled 10,000 requests per second on the platform.")), 1)

    def test_a_library_variant_can_vouch_for_its_own_numbers(self):
        self.assertEqual(self.flags("Cut manual deal research from about 4 hours to 5 minutes with an automated screening workflow.", library=[]), [])
        self.assertEqual(len(self.flags("Cut deal research from 9 hours to 2 minutes.", library=LIBRARY)), 2)           # each number that is not the source's is its own flag


class TestTemporal(unittest.TestCase):
    def test_a_tool_released_after_the_role_ended_is_flagged_and_blocks(self):
        doc = resume(intern=["Built agent workflows with LangGraph and the Model Context Protocol."])
        flags = drift.check_all(doc, MASTER, library_texts=LIBRARY)
        temporal = [f for f in flags if f.kind == "temporal"]
        self.assertEqual({f.detail.split(" (")[0] for f in temporal}, {"names langgraph", "names model context protocol"})
        self.assertTrue(all(f.blocking for f in temporal))
        self.assertIn("ended 2022-08", temporal[0].detail)

    def test_the_same_tools_under_a_role_that_is_still_running_are_fine(self):
        self.assertEqual(drift.check_temporal(resume(acme=["Built agent workflows with LangGraph, Claude Code and MCP servers."])), [])

    def test_a_tool_that_already_existed_is_fine(self):
        self.assertEqual(drift.check_temporal(resume(intern=["Wrote REST services with FastAPI and Docker."])), [])

    def test_a_word_that_merely_contains_a_tool_name_is_not_the_tool(self):
        self.assertEqual(drift.check_temporal(resume(intern=["Reviewed copilot-free workflows; used a geminiated build label."])), [])


class TestUndeclared(unittest.TestCase):
    def flags(self, acme=(), projects=(), library=None):
        return drift.check_undeclared(resume(acme=acme, projects=projects), MASTER, library if library is not None else LIBRARY)

    def test_a_library_variant_or_a_source_line_word_for_word_is_declared(self):
        self.assertEqual(self.flags(acme=[LIBRARY[0]]), [])
        self.assertEqual(self.flags(acme=["Operated a 46-container platform across 13 environments and 3 AWS regions."]), [])      # the source line, its bold id removed

    def test_formatting_and_punctuation_do_not_make_a_bullet_undeclared(self):
        self.assertEqual(self.flags(acme=["cut manual deal research from about 4 hours to 5 minutes with an automated screening workflow, so analysts review rather than search"]), [])

    def test_a_bullet_reworded_after_the_facts_were_checked_is_flagged(self):
        flags = self.flags(acme=["Led the migration of the whole platform to Kubernetes across 13 environments."])
        self.assertEqual([f.kind for f in flags], ["undeclared"])

    def test_only_experience_bullets_are_checked(self):
        self.assertEqual(self.flags(projects=["Open Shelves: a self-hosted platform on a local Kubernetes cluster."]), [])


class TestOutbound(unittest.TestCase):
    TODAY = __import__("datetime").date(2026, 11, 3)

    def flags(self, text, library=None):
        return drift.check_outbound(text, MASTER, library if library is not None else LIBRARY, self.TODAY)

    def kinds(self, text):
        return [f.kind for f in self.flags(text)]

    def test_tenure_is_the_months_actually_worked_not_the_span_from_the_first_job(self):
        # Acme Oct 2023 to Nov 2026 inclusive is 38 months, the 2022 internship 3 more: 41 months
        self.assertEqual(drift.tenure_years(MASTER, self.TODAY), round(41 / 12, 2))

    def test_an_experience_claim_within_the_tenure_passes_and_one_beyond_it_is_flagged(self):
        self.assertEqual(self.kinds("I have 3 years of experience building Python services."), [])
        self.assertEqual(self.kinds("I have over three years of experience building Python services."), [])             # 3.42 years held
        self.assertEqual(self.kinds("I have over four years of experience building Python services."), ["tenure"])
        self.assertEqual(self.kinds("I have 5 years of Python."), ["tenure"])
        self.assertEqual(self.kinds("I have more than 3 years of Python."), [])
        self.assertEqual(self.kinds("About 4 years of Python."), ["tenure"])

    def test_years_joined_to_genai_work_are_flagged_with_the_wording_the_source_asks_for(self):
        got = self.flags("I have over three years of experience building Python services and GenAI features at Acme.")
        self.assertEqual([f.kind for f in got], ["genai_years"])
        self.assertIn("recent ones on GenAI", got[0].detail)

    def test_the_wording_the_source_asks_for_is_not_flagged(self):
        self.assertEqual(self.kinds("I have 3 years at Acme, the recent ones on GenAI features."), [])
        self.assertEqual(self.kinds("I have built GenAI features at Acme since 2025."), [])
        self.assertEqual(self.kinds("I have 3 years of experience with Python services. Recently I have built GenAI features."), [])      # two sentences: not joined

    def test_numbers_in_a_message_must_be_the_sources_and_a_promise_is_not_a_claim(self):
        self.assertEqual(self.kinds("I cut manual deal research from about 4 hours to 5 minutes."), [])
        self.assertEqual(self.kinds("I cut it by 73% last quarter."), ["metric_binding"])
        self.assertEqual(self.kinds("I will send the role, my resume and a two-line summary."), [])                       # spelled numbers other than years are not checked

    def test_a_message_with_nothing_to_check_has_no_flags_and_empty_text_is_safe(self):
        self.assertEqual(self.flags("Hi Sam, thanks for connecting. Would you be open to referring me?"), [])
        self.assertEqual(self.flags(""), [])
        self.assertEqual(drift.check_outbound("I have 9 years of experience.", "no jobs here", [], self.TODAY), [])                         # no tenure in the source to compare with: it says nothing rather than guess
        self.assertEqual(drift.check_outbound("I cut costs by 40%.", "no jobs here", [], self.TODAY)[0].kind, "metric_binding")           # but a metric still needs the source


class TestWiring(unittest.TestCase):
    def test_check_all_includes_the_new_kinds_and_strict_blocks_the_number_check_but_never_the_undeclared_one(self):
        doc = resume(acme=["Designed a 5-stage ingestion pipeline and led the Kubernetes migration."])
        loose = drift.check_all(doc, MASTER, library_texts=LIBRARY)
        kinds = {f.kind for f in loose}
        self.assertTrue({"metric_binding", "undeclared"} <= kinds)
        self.assertFalse([f for f in loose if f.kind in ("metric_binding", "undeclared") and f.blocking])
        strict = drift.check_all(doc, MASTER, library_texts=LIBRARY, strict=True)
        self.assertTrue(all(f.blocking for f in strict if f.kind == "metric_binding"))
        self.assertFalse([f for f in strict if f.kind == "undeclared" and f.blocking])


if __name__ == "__main__":
    unittest.main()
