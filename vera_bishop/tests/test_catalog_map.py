"""Tests — the lesson → recovered-corpus map is derived, deterministic and checkable.

The map in ``qaz_academy/data/lesson_resources.json`` is only worth committing if
it can be recomputed exactly and if drift fails a test. These tests cover the
matcher on small synthetic trees, the staleness comparison, and — when the
durable corpus is present — the committed artefact itself.

The corpus tests skip with a reason when ``.corpus/qaz_codex`` has not been
built, exactly like the corpus tool's own tests: a fresh checkout should not fail
because a disposable artefact is absent, and it must never pass silently.
"""
import json
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

from qaz_academy import load_syllabus
from vera_bishop.tools import catalog_map


@dataclass
class FakeLesson:
    id: str
    title: str


@dataclass
class FakeUnit:
    id: str
    track: str
    title: str
    lessons: list


DOMAIN_LANGUAGE = "file:qaz_education/drive2_domains/05_Language_and_Communication_full_depth.md"
DOMAIN_MATH = "file:qaz_education/drive2_domains/06_Mathematics_full_depth.md"
THOMAS_GEOMETRY = (
    "file:qaz_education/Thomas_Compendium_Section_12_Geometry_Topology_Spatial_Notation_v2.md"
)
CHEATSHEETS = "file:qaz_education/drive2_pdf_text/Complete_Compendium_All_CheatSheets.md"

RESOURCES = (
    catalog_map.Resource(DOMAIN_LANGUAGE, "Domain 5 — Language & Communication — full depth"),
    catalog_map.Resource(DOMAIN_MATH, "Domain 6 — Mathematics — full depth"),
    catalog_map.Resource(THOMAS_GEOMETRY, "Section 12 — Geometry, Topology & Spatial Notation"),
    catalog_map.Resource(CHEATSHEETS, "Complete Compendium"),
)

FAMILIES = {
    "languages": (DOMAIN_LANGUAGE,),
    "mathematics": (DOMAIN_MATH,),
}


def units():
    return (
        FakeUnit("MATH-GEO", "mathematics", "Measurement and Geometry",
                 [FakeLesson("M-1", "Perimeter and Area")]),
        FakeUnit("LANG-SOUND", "languages", "Sounds Around Us",
                 [FakeLesson("L-1", "Hear the First Sound")]),
        FakeUnit("NAV-1", "navigation", "Celestial Navigation",
                 [FakeLesson("N-1", "Reading a Sextant")]),
    )


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.mapping = catalog_map.plan(units(), RESOURCES, FAMILIES)
        self.rows = {row.lesson: row for row in self.mapping.rows}

    def test_a_shared_heading_word_makes_a_section_match(self):
        row = self.rows["M-1"]
        self.assertEqual(row.basis, "section")
        self.assertEqual(row.resource, THOMAS_GEOMETRY)
        self.assertIn("geometry", row.matched)

    def test_a_track_family_is_the_documented_fallback(self):
        row = self.rows["L-1"]
        self.assertEqual(row.basis, "family")
        self.assertEqual(row.resource, DOMAIN_LANGUAGE)
        self.assertEqual(row.matched, ())

    def test_a_track_with_no_family_and_no_match_is_unmapped_with_a_reason(self):
        row = self.rows["N-1"]
        self.assertIsNone(row.resource)
        self.assertEqual(row.basis, "unmapped")
        self.assertIn("no family document", row.reason)
        self.assertIn("sextant", row.reason.lower())

    def test_no_row_cites_a_document_outside_the_corpus(self):
        known = {resource.source for resource in RESOURCES}
        for row in self.mapping.rows:
            if row.resource is not None:
                self.assertIn(row.resource, known)

    def test_partial_words_do_not_match(self):
        # "Probabilistic" is not "Probability": only whole subject words count.
        mapping = catalog_map.plan(
            (FakeUnit("M-P", "mathematics", "Probabilistic Reasoning",
                      [FakeLesson("M-9", "Chance Trees")]),),
            (catalog_map.Resource("file:qaz_education/x_Probability.md",
                                  "Section 15 — Probability and Statistics"),),
            {},
        )
        self.assertEqual(mapping.rows[0].basis, "unmapped")

    def test_a_missing_family_document_leaves_its_lessons_unmapped(self):
        mapping = catalog_map.plan(
            (FakeUnit("LANG-X", "languages", "Sounds Around Us",
                      [FakeLesson("L-9", "Hear the First Sound")]),),
            RESOURCES,
            {"languages": ("file:qaz_education/not-ingested.md",)},
        )
        row = mapping.rows[0]
        self.assertEqual(row.basis, "unmapped")
        self.assertIsNone(row.resource)

    def test_coverage_counts_are_derived(self):
        self.assertEqual(self.mapping.coverage["lessons"], 3)
        self.assertEqual(self.mapping.coverage["section"], 1)
        self.assertEqual(self.mapping.coverage["family"], 1)
        self.assertEqual(self.mapping.coverage["unmapped"], 1)
        self.assertEqual(self.mapping.coverage["mapped"], 2)


class DeterminismTest(unittest.TestCase):
    def test_the_same_input_renders_the_same_bytes(self):
        first = catalog_map.render(catalog_map.plan(units(), RESOURCES, FAMILIES), RESOURCES)
        second = catalog_map.render(catalog_map.plan(units(), RESOURCES, FAMILIES), RESOURCES)
        self.assertEqual(first, second)
        payload = json.loads(first)
        self.assertEqual(payload["schema"], catalog_map.SCHEMA_VERSION)
        self.assertEqual([row["id"] for row in payload["lessons"]], ["M-1", "L-1", "N-1"])

    def test_resource_order_does_not_change_the_result(self):
        forward = catalog_map.plan(units(), RESOURCES, FAMILIES)
        backward = catalog_map.plan(units(), tuple(reversed(RESOURCES)), FAMILIES)
        self.assertEqual(forward, backward)


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.stored = catalog_map.plan(units(), RESOURCES, FAMILIES)

    def test_an_unchanged_map_has_no_differences(self):
        self.assertEqual(catalog_map.compare(self.stored, self.stored), [])

    def test_a_changed_row_is_named(self):
        rows = list(self.stored.rows)
        rows[0] = catalog_map.Row(rows[0].lesson, rows[0].unit, DOMAIN_MATH, "family")
        changed = catalog_map.Mapping(tuple(rows)).with_coverage()
        messages = catalog_map.compare(self.stored, changed)
        self.assertTrue(any("M-1" in message and DOMAIN_MATH in message for message in messages), messages)

    def test_a_coverage_regression_is_reported(self):
        rows = tuple(
            catalog_map.Row(row.lesson, row.unit, None, "unmapped", (), "dropped")
            for row in self.stored.rows
        )
        regressed = catalog_map.Mapping(rows).with_coverage()
        messages = catalog_map.compare(self.stored, regressed)
        self.assertTrue(any("coverage regressed" in message for message in messages), messages)


class MissingCorpusTest(unittest.TestCase):
    def test_an_absent_corpus_is_a_distinct_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = catalog_map.check(home=Path(tmp))
            self.assertEqual(report.status, 2)
            self.assertIn("corpus", " ".join(report.messages))
            self.assertEqual(catalog_map.main(["--check", "--home", tmp]), 2)


class CommittedMapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = catalog_map.load_resources()
        if not cls.resources:
            raise unittest.SkipTest("no durable corpus: run python -m vera_bishop.tools.corpus --rebuild")
        cls.syllabus = load_syllabus()
        cls.map = catalog_map.plan(cls.syllabus.units, cls.resources)

    def test_the_committed_artefact_matches_the_corpus_and_syllabus(self):
        report = catalog_map.check()
        self.assertEqual(report.status, 0, report.messages)
        self.assertEqual(report.coverage, self.map.coverage)

    def test_every_lesson_is_accounted_for(self):
        self.assertEqual(self.map.coverage["lessons"], len(list(self.syllabus.lessons())))
        self.assertEqual(len(self.map.rows), len(list(self.syllabus.lessons())))
        self.assertEqual(
            [row.lesson for row in self.map.rows],
            [lesson.id for lesson in self.syllabus.lessons()],
        )

    def test_every_section_match_names_evidence_and_every_unmapped_row_a_reason(self):
        for row in self.map.rows:
            with self.subTest(lesson=row.lesson):
                if row.basis == "section":
                    self.assertTrue(row.matched)
                if row.basis == "unmapped":
                    self.assertTrue(row.reason.strip())

    def test_rebuilding_twice_produces_identical_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lesson_resources.json"
            first = catalog_map.rebuild(path)
            self.assertEqual(first.status, 0, first.messages)
            initial = path.read_bytes()
            second = catalog_map.rebuild(path)
            self.assertEqual(second.status, 0, second.messages)
            self.assertEqual(path.read_bytes(), initial)
            self.assertEqual(path.read_text(encoding="utf-8"), catalog_map.render(self.map, self.resources))
            self.assertEqual([item.name for item in Path(tmp).iterdir()], ["lesson_resources.json"])

    def test_a_tampered_artefact_is_caught(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lesson_resources.json"
            payload = json.loads(catalog_map.render(self.map, self.resources))
            payload["lessons"][0]["resource"] = catalog_map.TRACK_FAMILIES["science"][0]
            payload["lessons"][0]["basis"] = "family"
            payload["lessons"][0]["matched"] = []
            path.write_text(json.dumps(payload), encoding="utf-8")
            report = catalog_map.check(path)
            self.assertEqual(report.status, 1)
            self.assertTrue(any(payload["lessons"][0]["id"] in message for message in report.messages))


if __name__ == "__main__":
    unittest.main()
