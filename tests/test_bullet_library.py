"""Unit tests for the bullet-variant library (src/resume/bullet_library.py)."""

import tempfile
import unittest
from pathlib import Path

from src.resume.bullet_library import (
    Achievement,
    BulletVariant,
    LibraryError,
    check_staleness,
    check_variant_metrics_traceable,
    compute_hash,
    find_stale_flavors,
    load_library,
    mark_used,
    save_library,
    select_for_flavor,
    select_variant,
)


def _make_achievement(aid="X-1", hash_="sha256:abc"):
    return Achievement(
        achievement_id=aid,
        source_fact_hash=hash_,
        variants=[
            BulletVariant(
                variant_id=f"{aid}.backend", angle="backend", text="Built backend thing.",
                keywords=["python", "backend"], validated=True,
                validated_against_hash=hash_, validated_date="2026-09-21",
                validation_method="entailment-check", status="active",
            ),
            BulletVariant(
                variant_id=f"{aid}.leadership", angle="leadership", text="Owned the rollout.",
                keywords=["ownership", "cross-team"], validated=True,
                validated_against_hash=hash_, validated_date="2026-09-21",
                validation_method="entailment-check", status="active",
            ),
        ],
    )


class TestComputeHash(unittest.TestCase):
    def test_same_text_same_hash(self):
        self.assertEqual(compute_hash("hello world"), compute_hash("hello world"))

    def test_whitespace_normalization_is_stable(self):
        self.assertEqual(compute_hash("hello   world\n\nfoo"), compute_hash("hello world foo"))

    def test_different_text_different_hash(self):
        self.assertNotEqual(compute_hash("hello world"), compute_hash("hello galaxy"))


class TestBulletVariantValidation(unittest.TestCase):
    def test_rejects_unknown_angle(self):
        with self.assertRaises(LibraryError):
            BulletVariant(variant_id="X-1.bogus", angle="not_a_real_angle", text="t")

    def test_rejects_unknown_status(self):
        with self.assertRaises(LibraryError):
            BulletVariant(variant_id="X-1.a", angle="backend", text="t", status="not_a_real_status")

    def test_is_stale_true_on_hash_mismatch(self):
        v = BulletVariant(variant_id="X-1.a", angle="backend", text="t", validated_against_hash="sha256:old")
        self.assertTrue(v.is_stale("sha256:new"))

    def test_is_stale_false_on_hash_match(self):
        v = BulletVariant(variant_id="X-1.a", angle="backend", text="t", validated_against_hash="sha256:same")
        self.assertFalse(v.is_stale("sha256:same"))


class TestSelectVariant(unittest.TestCase):
    def test_picks_highest_overlap_variant(self):
        ach = _make_achievement()
        sel = select_variant(ach, jd_keywords={"python", "backend"})
        self.assertEqual(sel.variant.variant_id, "X-1.backend")
        self.assertIn("backend", sel.matched_keywords)

    def test_must_have_terms_weighted_higher(self):
        ach = _make_achievement()
        # "ownership" alone (1x) vs "python" as a must-have (3x) should favor backend.
        sel = select_variant(ach, jd_keywords={"python", "ownership"}, must_have={"python"})
        self.assertEqual(sel.variant.variant_id, "X-1.backend")

    def test_returns_none_when_no_eligible_variant(self):
        ach = _make_achievement()
        for v in ach.variants:
            v.status = "retired"
        self.assertIsNone(select_variant(ach, jd_keywords={"python"}))

    def test_excludes_stale_variants(self):
        ach = _make_achievement(hash_="sha256:current")
        ach.source_fact_hash = "sha256:changed"  # now every variant is stale
        self.assertIsNone(select_variant(ach, jd_keywords={"python"}))

    def test_flags_tie(self):
        ach = _make_achievement()
        # Neither variant's tags overlap with this JD at all -> both score 0 -> tie.
        sel = select_variant(ach, jd_keywords={"totally_unrelated_term"})
        self.assertTrue(sel.tie_broken)


class TestSelectForFlavor(unittest.TestCase):
    def test_missing_achievement_id_returns_none(self):
        lib = {"X-1": _make_achievement()}
        result = select_for_flavor(lib, ["X-1", "NOT-IN-LIBRARY"], jd_keywords={"python"})
        self.assertEqual(result["NOT-IN-LIBRARY"], None)
        self.assertIsNotNone(result["X-1"])


class TestCheckStaleness(unittest.TestCase):
    def test_no_stale_variants_when_hashes_match(self):
        lib = {"X-1": _make_achievement()}
        self.assertEqual(check_staleness(lib), [])

    def test_detects_stale_variants_after_source_edit(self):
        lib = {"X-1": _make_achievement()}
        lib["X-1"].source_fact_hash = "sha256:edited"
        stale = check_staleness(lib)
        self.assertIn("X-1.backend", stale)
        self.assertIn("X-1.leadership", stale)


class TestCheckVariantMetricsTraceable(unittest.TestCase):
    def test_flags_number_not_in_cited_source(self):
        unverified = check_variant_metrics_traceable("Cut latency by 99%.", "Cut latency by 40%.")
        self.assertIn("99%", unverified)

    def test_does_not_flag_number_present_in_source(self):
        unverified = check_variant_metrics_traceable("Cut latency by 40%.", "Cut latency by 40%.")
        self.assertEqual(unverified, [])

    def test_ignores_bare_years(self):
        unverified = check_variant_metrics_traceable("Shipped it in 2024.", "No years here at all.")
        self.assertEqual(unverified, [])


class TestMarkUsedAndFindStaleFlavors(unittest.TestCase):
    def test_mark_used_records_flavor_once(self):
        lib = {"X-1": _make_achievement()}
        mark_used(lib, "X-1", "X-1.backend", "Acme_Backend")
        mark_used(lib, "X-1", "X-1.backend", "Acme_Backend")  # duplicate call, no double-record
        self.assertEqual(lib["X-1"].variants[0].used_in, ["Acme_Backend"])

    def test_find_stale_flavors_empty_when_nothing_stale(self):
        lib = {"X-1": _make_achievement()}
        mark_used(lib, "X-1", "X-1.backend", "Acme_Backend")
        self.assertEqual(find_stale_flavors(lib), {})

    def test_find_stale_flavors_flags_only_flavors_that_used_the_stale_variant(self):
        lib = {"X-1": _make_achievement()}
        mark_used(lib, "X-1", "X-1.backend", "Acme_Backend")
        mark_used(lib, "X-1", "X-1.leadership", "Other_Flavor_Never_Touched")
        lib["X-1"].source_fact_hash = "sha256:edited"  # both variants now stale
        stale_flavors = find_stale_flavors(lib)
        self.assertIn("Acme_Backend", stale_flavors)
        self.assertIn("Other_Flavor_Never_Touched", stale_flavors)
        self.assertIn("X-1.backend", stale_flavors["Acme_Backend"])


class TestLoadSaveRoundTrip(unittest.TestCase):
    def test_save_then_load_preserves_content(self):
        lib = {"X-1": _make_achievement()}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "library.yaml"
            save_library(lib, path)
            reloaded = load_library(path)
            self.assertEqual(set(reloaded.keys()), {"X-1"})
            self.assertEqual(reloaded["X-1"].source_fact_hash, "sha256:abc")
            self.assertEqual(len(reloaded["X-1"].variants), 2)
            self.assertEqual(reloaded["X-1"].variants[0].variant_id, "X-1.backend")

    def test_load_missing_file_returns_empty_dict(self):
        self.assertEqual(load_library("/nonexistent/path/library.yaml"), {})


if __name__ == "__main__":
    unittest.main()
