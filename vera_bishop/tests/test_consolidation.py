"""Consolidation: repetition becomes one claim, and the originals are untouched."""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from vera_bishop import build
from vera_bishop.branches.memory.consolidation import Consolidator
from vera_bishop.branches.memory.lifecycle import MemoryLifecycle
from vera_bishop.sandbox.world import default_world


class FakeMemory:
    """A Codex-shaped sink. Returns stable ids and keeps the call, not a file."""

    def __init__(self) -> None:
        self.written: list[dict] = []

    def remember(self, **kwargs) -> str:
        self.written.append(kwargs)
        return f"mem-{len(self.written):04d}"


def fill(store: MemoryLifecycle, subject: str, count: int, *,
         start: int = 1, step: int = 1, salience: float = 0.6,
         verb: str = "saw") -> list[str]:
    ids = []
    for index in range(count):
        record = store.write(kind="percept", subject=subject, verb=verb,
                             detail="at (1.0, 2.0)", salience=salience,
                             tick=start + index * step)
        ids.append(record.record_id)
    store.pass_tick(start + count * step + 5)
    return ids


class TestConsolidationGate(unittest.TestCase):
    def setUp(self):
        self.memory = FakeMemory()
        self.store = MemoryLifecycle(seed=7)

    def test_four_sightings_are_not_enough(self):
        fill(self.store, "cat", 4)
        report = Consolidator(self.memory, minimum_support=5).run(self.store, tick=20)
        self.assertEqual(report.summaries, [])
        self.assertEqual(report.deferred, 1)
        self.assertEqual(self.memory.written, [])

    def test_five_sightings_across_ticks_become_one_semantic_record(self):
        evidence = fill(self.store, "cat", 5, start=2, step=2)
        report = Consolidator(self.memory, minimum_support=5, minimum_span=3).run(
            self.store, tick=20)
        self.assertEqual(len(report.summaries), 1)
        self.assertEqual(len(self.memory.written), 1)
        summary = report.summaries[0]
        self.assertEqual(summary.subject, "cat")
        self.assertEqual(summary.support, 5)
        self.assertEqual((summary.first_tick, summary.last_tick), (2, 10))
        self.assertEqual(summary.evidence, tuple(evidence))
        self.assertIn("repeatedly saw: cat", summary.content)
        self.assertIn("5 times between tick 2 and tick 10", summary.content)

        call = self.memory.written[0]
        self.assertEqual(call["kind"], "semantic")
        self.assertEqual(call["source"], "consolidation")
        # Repetition is inferred, never promoted to direct observation.
        self.assertEqual(call["verification"], "inferred")
        self.assertIn("semantic", call["tags"])
        self.assertIn("subject:cat", call["tags"])
        self.assertIn("support:5", call["tags"])
        self.assertIn(f"evidence:{evidence[0]}", call["tags"])

    def test_five_in_one_tick_is_one_moment_not_a_pattern(self):
        fill(self.store, "cat", 5, start=3, step=0)
        report = Consolidator(self.memory, minimum_support=5, minimum_span=3).run(
            self.store, tick=20)
        self.assertEqual(report.summaries, [])
        self.assertEqual(report.deferred, 1)

    def test_low_salience_does_not_qualify(self):
        fill(self.store, "moth", 8, salience=0.1)
        report = Consolidator(self.memory, minimum_support=5).run(self.store, tick=20)
        self.assertEqual(report.summaries, [])
        self.assertEqual(self.memory.written, [])

    def test_summary_cites_at_most_eight_ids(self):
        fill(self.store, "lamp", 12)
        report = Consolidator(self.memory, minimum_support=5, max_evidence=8).run(
            self.store, tick=30)
        self.assertEqual(len(report.summaries), 1)
        self.assertEqual(len(report.summaries[0].evidence), 8)
        self.assertEqual(report.summaries[0].support, 12)

    def test_originals_are_never_edited_or_removed(self):
        fill(self.store, "cat", 6)
        before = {record_id: record.to_dict()
                  for record_id, record in self.store.records.items()}
        Consolidator(self.memory).run(self.store, tick=20)
        after = {record_id: record.to_dict()
                 for record_id, record in self.store.records.items()}
        self.assertEqual(before, after)


class TestIdempotenceAndPersistence(unittest.TestCase):
    def setUp(self):
        self.store = MemoryLifecycle(seed=11)
        fill(self.store, "cat", 6)
        self.memory = FakeMemory()

    def test_running_twice_at_the_same_tick_writes_once(self):
        store = Consolidator(self.memory)
        first = store.run(self.store, tick=20)
        second = store.run(self.store, tick=20)
        self.assertEqual(len(first.summaries), 1)
        self.assertEqual(second.summaries, [])
        self.assertEqual(second.examined, 0)
        self.assertEqual(len(self.memory.written), 1)

    def test_a_restart_does_not_repeat_a_summary(self):
        with tempfile.TemporaryDirectory(prefix="vera-cons-") as home:
            store = Consolidator(self.memory, path=Path(home) / "consolidation.json")
            store.run(self.store, tick=20)
            self.assertEqual(len(store), 1)
            reopened = Consolidator.open(home, self.memory)
            self.assertEqual([summary.to_dict() for summary in reopened.summaries],
                             [summary.to_dict() for summary in store.summaries])
            again = reopened.run(self.store, tick=20)
            self.assertEqual(again.summaries, [])
            self.assertEqual(len(self.memory.written), 1)

    def test_cadence_fires_once_and_not_twice(self):
        store = Consolidator(self.memory, cadence=12)
        self.assertFalse(store.due(11))
        self.assertTrue(store.due(12))
        store.run(self.store, tick=12)
        self.assertFalse(store.due(12))
        self.assertTrue(store.due(24))

    def test_same_inputs_give_byte_identical_summaries(self):
        first_memory, second_memory = FakeMemory(), FakeMemory()
        first_store = MemoryLifecycle(seed=99)
        second_store = MemoryLifecycle(seed=99)
        fill(first_store, "cat", 6)
        fill(second_store, "cat", 6)
        first = Consolidator(first_memory).run(first_store, tick=20)
        second = Consolidator(second_memory).run(second_store, tick=20)
        self.assertEqual([s.to_dict() for s in first.summaries],
                         [s.to_dict() for s in second.summaries])
        self.assertEqual(first.to_dict(), second.to_dict())


class TestLoopIntegration(unittest.TestCase):
    """The tick, not just the engine: summaries appear without being called."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="vera-cons-loop-")

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_the_loop_consolidates_on_its_own_cadence(self):
        vera = build(self.home, world=default_world())
        reports = [vera.tick() for _ in range(13)]
        passes = [r.mobius["memory"]["consolidation"]["last"] for r in reports
                  if r.mobius["memory"]["consolidation"]["last"] is not None]
        self.assertTrue(passes, "no consolidation pass was reported at tick 12")
        last = passes[0]
        self.assertEqual(last["tick"], 12)
        self.assertTrue(last["summaries"], "the pass found no subject worth summarising")
        self.assertGreaterEqual(vera.consolidation.runs, 1)
        hits = vera.memory.recall("repeatedly", limit=3, kind="semantic")
        self.assertTrue(hits, "a summary was written but cannot be recalled")
        self.assertIn("repeatedly", hits[0]["content"])

    def test_a_restart_keeps_summaries_and_does_not_duplicate_them(self):
        first = build(self.home, world=default_world())
        for _ in range(13):
            first.tick()
        count = len(first.consolidation)
        self.assertGreater(count, 0)
        second = build(self.home, world=default_world())
        self.assertEqual(len(second.consolidation), count)
        # Tick 13 is before the next cadence, so nothing may be re-summarised.
        second.tick()
        self.assertEqual(len(second.consolidation), count)


if __name__ == "__main__":
    unittest.main()
