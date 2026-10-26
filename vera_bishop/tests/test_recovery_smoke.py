"""The recovered core: it imports, it computes, and the gaps stay named.

These tests defend the property that matters more than a green runner: the
recovery is not allowed to become a stub. `core.cognition.*` must stay absent
(eleven modules were never recovered beyond placeholders), and every blocked
import must be declared in the gap table rather than silently skipped.

They also pin the one repair the recovery is allowed to make. Module 102 was
never cut off mid-body — all ten copies were byte-identical and one stray
closing triple quote had been appended after the code. `text_modules.repair()`
removes it only when removing it is what proves it stray: the body must not
parse, the last line must be exactly that quote, and deleting it must make the
body parse. A genuinely truncated module fails that last test and stays marked.
"""
from __future__ import annotations

import importlib
import json
import unittest

from vera_bishop.tools import recovery_smoke as smoke
from vera_bishop.tools import text_modules

# The recovery corpus lives at the repository root (`archive_extract/`), which a
# standalone checkout of the package does not carry. Skipping is the honest
# outcome there: the recovery is not broken, the material is simply not shipped.
NEEDS_ARCHIVE = unittest.skipUnless(
    smoke.PROVENANCE.exists(), "archive_extract/ recovery corpus not present"
)


@NEEDS_ARCHIVE
class TestRecoveredFilesAreUntouched(unittest.TestCase):
    def test_every_recovered_file_matches_its_recorded_sha256(self):
        report = smoke.build()
        self.assertTrue(report["files"]["unedited"], report["files"])
        self.assertEqual(report["files"]["checked"], 11)
        self.assertEqual(report["files"]["mismatched"], [])

    def test_module_102_is_no_longer_marked_truncated(self):
        provenance = json.loads(smoke.PROVENANCE.read_text(encoding="utf-8"))
        truncated = {m["module"] for m in provenance["modules"] if m["truncated"]}
        self.assertEqual(truncated, set())

    def test_the_only_repair_is_102_and_it_keeps_the_paste_digest(self):
        provenance = json.loads(smoke.PROVENANCE.read_text(encoding="utf-8"))
        repaired = [m for m in provenance["modules"] if m.get("repaired")]
        self.assertEqual([m["module"] for m in repaired], [102])
        record = repaired[0]
        # The paste digest is preserved, so the edit is auditable rather than
        # destructive, and it is provably not the digest of what was written.
        self.assertEqual(
            record["sha256_recovered"],
            "6210be2548d10c34bb8a5c02168d2030bf0a179f88a4da1f0447ffc8e2ed9330",
        )
        self.assertNotEqual(record["sha256"], record["sha256_recovered"])
        self.assertIn("fence artifact", record["repaired"])


class TestTheRepairRule(unittest.TestCase):
    """The repair must never invent the end of a module."""

    def test_a_real_placeholder_body_is_left_alone(self):
        # Cut off mid-docstring: no trailing quote, nothing to strip.
        body = 'def f():\n    """\n    this module was cut off here\n'
        self.assertEqual(text_modules.repair(body, "x.py"), (body, None))

    def test_a_quote_that_shares_a_line_with_code_is_left_alone(self):
        body = 'X = 1\ny = """oops\n'
        self.assertEqual(text_modules.repair(body, "x.py"), (body, None))

    def test_a_trailing_artifact_on_a_complete_body_is_removed(self):
        body = 'X = 1\n' + text_modules.ARTIFACT + "\n"
        repaired, note = text_modules.repair(body, "x.py")
        self.assertEqual(repaired, "X = 1\n")
        self.assertIn("fence artifact", note)

    def test_an_already_valid_body_is_not_touched(self):
        body = '"""Doc."""\nX = 1\n'
        self.assertEqual(text_modules.repair(body, "x.py"), (body, None))


@NEEDS_ARCHIVE
class TestWhatImports(unittest.TestCase):
    def setUp(self):
        self.report = smoke.build()

    def test_all_eleven_recovered_modules_import_with_their_public_names(self):
        self.assertEqual(self.report["imported"], 11, self.report["imported_modules"])
        self.assertEqual(self.report["blocked"], [])
        self.assertIn("core.learning.experience", self.report["imported_modules"])
        self.assertIn("core.learning.consolidation", self.report["imported_modules"])

    def test_consolidation_now_imports_the_experience_module_for_real(self):
        with smoke._importable():
            consolidation = importlib.import_module("core.learning.consolidation")
            experience = importlib.import_module("core.learning.experience")
            self.assertIs(consolidation.ExperienceBuffer, experience.ExperienceBuffer)

    def test_every_blocked_import_is_declared(self):
        declared = set(self.report["gaps"]) | {
            m for gap in self.report["gaps"].values() for m in gap.get("blocks", [])
        }
        for name in self.report["blocked"]:
            self.assertIn(name, declared, f"{name} blocked without a declared gap")

    def test_the_absent_cognition_modules_were_not_stubbed(self):
        """A stub here would turn module 099 green while hiding the loss."""
        with smoke._importable():
            for name in ("core.cognition.attention", "core.cognition.causal",
                         "core.cognition.concepts"):
                with self.assertRaises(ModuleNotFoundError):
                    importlib.import_module(name)

    def test_eleven_gaps_are_declared_each_with_a_placeholder_line_count(self):
        self.assertEqual(len(self.report["gaps"]), 11)
        self.assertIn("core.cognition.causal", self.report["gaps"])
        causal = self.report["gaps"]["core.cognition.causal"]
        self.assertEqual(causal["module"], 70)
        self.assertEqual(causal["placeholder_lines"], 4)
        self.assertEqual(len(causal["symbols"]), 7)
        for gap in self.report["gaps"].values():
            self.assertGreater(gap["placeholder_lines"], 0)


@NEEDS_ARCHIVE
class TestWhatComputes(unittest.TestCase):
    def setUp(self):
        self.behaviour = smoke.build()["behaviour"]

    def test_the_coordinator_accepts_and_moves_the_target(self):
        coord = self.behaviour["coordinator"]
        self.assertEqual(coord["status"], "ACCEPTED")
        self.assertEqual(coord["applied_weight"], 0.04)  # 0.8 * 0.5 * 0.1
        self.assertEqual(coord["target_value"], 0.04)
        self.assertEqual(coord["records"], 1)

    def test_the_experience_buffer_takes_the_accepted_record(self):
        exp = self.behaviour["experience"]
        self.assertEqual(exp["experience_id"], "exp-00000001")
        self.assertEqual(exp["weighted_priority"], 0.5)  # mean of 1.0, 1.0, 1.0
        self.assertEqual(exp["replay_count"], 1)
        self.assertEqual(exp["buffer_size"], 1)
        self.assertEqual(exp["by_target"], 1)

    def test_consolidation_qualifies_the_replayed_experience(self):
        cons = self.behaviour["consolidation"]
        self.assertEqual(cons["status"], "QUALIFIED")
        self.assertEqual(cons["score"], 0.6)
        self.assertEqual(cons["reason"], "REPLAY_SUPPORTED")
        self.assertEqual(cons["qualified"], 1)

    def test_the_recovered_modules_pass_their_own_self_tests(self):
        results = self.behaviour["module_self_tests"]
        self.assertEqual(set(results), {"experience", "consolidation"})
        self.assertEqual(sum(results["experience"].values()), 6)
        self.assertEqual(len(results["experience"]), 6)
        self.assertEqual(sum(results["consolidation"].values()), 8)
        self.assertEqual(len(results["consolidation"]), 8)

    def test_the_coordinators_weight_drives_reinforcement(self):
        reinf = self.behaviour["reinforcement"]
        self.assertEqual(reinf["net_value"], 0.004)  # 0.04 * 1.0 * 0.1
        self.assertEqual(reinf["signal_count"], 1)
        self.assertEqual(reinf["polarity"], "NEUTRAL")  # below the 0.10 threshold

    def test_polarity_is_reachable_in_both_directions(self):
        thresholds = self.behaviour["reinforcement"]["thresholds"]
        self.assertEqual(thresholds["fire"], {"net": 0.19, "polarity": "POSITIVE"})
        self.assertEqual(thresholds["ice"], {"net": -0.19, "polarity": "NEGATIVE"})

    def test_the_other_modules_compute_their_documented_values(self):
        self.assertEqual(self.behaviour["adaptation"]["value"], 0.025)
        self.assertEqual(self.behaviour["association"]["evidence"], 1)
        self.assertEqual(self.behaviour["contradictions"]["status"], "OPEN")
        self.assertEqual(self.behaviour["entity_identity"]["entity_id"], "person:tom")
        self.assertTrue(self.behaviour["checkpoints"]["roundtrip"])

    def test_no_assertion_failures(self):
        report = smoke.build()
        self.assertEqual(report["assertion_failures"], [])
        self.assertTrue(report["ok"])


@NEEDS_ARCHIVE
class TestModule099IsReportedNotFixed(unittest.TestCase):
    def test_counts_are_the_real_ones(self):
        summary = smoke.build()["behaviour"]["module_099"]
        self.assertEqual(summary["total"], 17)
        self.assertEqual(summary["passed"], 0)
        self.assertEqual(summary["failed"], 17)
        self.assertFalse(summary["success"])
        # The learning modules now exist, so every remaining failure is the same
        # fact: the eleven cognitive modules are absent. Eleven import checks and
        # five causal checks raise ModuleNotFoundError; the sixteenth is the
        # cross-module check, which reports "Failed: <names>" instead.
        self.assertEqual(summary["failures"], ["Failed", "ModuleNotFoundError"])

    def test_the_recovered_test_file_is_not_edited_to_pass(self):
        source = (smoke.RECOVERED / "tests/cognition/test_cognitive_integration.py").read_text(
            encoding="utf-8")
        self.assertIn('COGNITIVE_MODULES = (', source)
        self.assertIn('"core.cognition.attention"', source)
        # An edited-to-pass test would have lost or weakened its assertions.
        self.assertGreaterEqual(source.count("raise AssertionError"), 8)
        self.assertIn("self.record(\n                    f\"import:{module_name}\",\n                    False,", source)


@NEEDS_ARCHIVE
class TestDeterminism(unittest.TestCase):
    def test_two_builds_render_identically(self):
        first = smoke.render(smoke.build())
        second = smoke.render(smoke.build())
        self.assertEqual(first, second)

    def test_check_mode_agrees_with_the_written_report(self):
        self.assertEqual(smoke.main(["--check"]), 0)


if __name__ == "__main__":
    unittest.main()
