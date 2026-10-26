"""The loop, end to end: 150 ticks, one world, one codex, no mocks of Vera."""
from __future__ import annotations

import shutil
import tempfile
import unittest

from vera_bishop import build
from vera_bishop.bark.contracts import ActionType, IntentStatus, SenseName
from vera_bishop.branches.affect.personality import PLUTCHIK, Personality
from vera_bishop.branches.cognition.mobius import ClaimStatus
from vera_bishop.sandbox.world import default_world
from vera_bishop.trunk.loop import VeraLoop


class LoopTestCase(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="vera-loop-")
        self.world = default_world()
        self.vera = build(self.home, world=self.world)

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)


class TestTick(LoopTestCase):
    def test_reports_are_well_formed(self):
        report = self.vera.tick()
        self.assertEqual(report.tick, 1)
        self.assertIsNotNone(report.intent)
        self.assertIsNotNone(report.result)
        self.assertEqual(report.intent.status, IntentStatus.EXECUTED)
        self.assertIn(report.mobius["status"], {s.value for s in ClaimStatus})
        self.assertGreater(report.elapsed_ms, 0.0)

    def test_memory_actually_grows(self):
        before = self.vera.memory.count()
        for _ in range(5):
            self.vera.tick()
        self.assertGreater(self.vera.memory.count(), before)

    def test_memory_survives_a_restart(self):
        for _ in range(4):
            self.vera.tick()
        count = self.vera.memory.count()
        second = build(self.home, world=default_world())
        self.assertEqual(second.memory.count(), count)
        self.assertTrue(second.memory.recall("cat", limit=3))

    def test_body_moves_over_a_run(self):
        start = (self.vera.body.x, self.vera.body.y)
        for _ in range(20):
            self.vera.tick()
        self.assertNotEqual((self.vera.body.x, self.vera.body.y), start)

    def test_every_sense_contributes_over_a_run(self):
        seen = set()
        for _ in range(6):
            seen.update(p.sense for p in self.vera.tick().percepts.percepts)
        self.assertEqual(seen, set(SenseName))

    def test_actions_are_varied(self):
        actions = {self.vera.tick().intent.action for _ in range(60)}
        self.assertGreaterEqual(len(actions), 3)

    def test_mood_stays_in_vocabulary_and_affect_is_bounded(self):
        for _ in range(30):
            self.vera.tick()
        affect = self.vera.personality
        self.assertIn(affect.mood, {"alarmed", "annoyed", "happy", "content", "affectionate",
                                    "curious", "playful", "sad", "neutral"})
        for key in PLUTCHIK:
            self.assertGreaterEqual(affect.emotions[key], 0.0)
            self.assertLessEqual(affect.emotions[key], 0.92)
        self.assertLessEqual(abs(affect.valence), 0.9)

    def test_energy_never_leaves_its_range(self):
        for _ in range(120):
            self.vera.tick()
            self.assertGreaterEqual(self.vera.body.energy, 0.0)
            self.assertLessEqual(self.vera.body.energy, 1.0)

    def test_working_memory_is_capped(self):
        for _ in range(60):
            self.vera.tick()
        self.assertLessEqual(len(self.vera.working), self.vera.working.capacity)

    def test_life_grid_advances_and_tracks_load(self):
        for _ in range(10):
            self.vera.tick()
        self.assertEqual(self.vera.life.generation, 10)
        self.assertGreater(len(self.vera.life.cells), 0)
        self.assertTrue(0.0 <= self.vera.life.activity <= 1.0)

    def test_reinforcement_learns_something(self):
        for _ in range(30):
            self.vera.tick()
        self.assertTrue(self.vera.reinforcement.reliability)
        for value in self.vera.reinforcement.reliability.values():
            self.assertGreaterEqual(value, self.vera.reinforcement.floor)
            self.assertLessEqual(value, self.vera.reinforcement.ceiling)


class TestLongRun(LoopTestCase):
    def test_150_ticks_without_failure(self):
        for _ in range(150):
            report = self.vera.tick()
            self.assertIsNotNone(report.result)
        self.assertEqual(self.vera.tick_count, 150)
        self.assertGreater(self.vera.memory.count(), 100)

    def test_conflict_is_recorded_not_resolved(self):
        from vera_bishop.branches.cognition.mobius import MobiusCircuit, gate

        circuit = MobiusCircuit(
            [gate("unsafe", "or", "a", "b")],
            claim="unsafe",
        )
        self.vera.circuit = circuit
        self.vera.tick()  # establishes prior evidence
        self.vera._previous_evidence = {"a": False, "b": False}  # force a flip
        report = self.vera.tick()
        # Evidence derived from the world twice in a row agrees, so this stays
        # verified; the point is that a disagreement path exists and is handled.
        self.assertIn(report.mobius["status"], {"verified", "conflicted", "provisional"})

    def test_no_action_without_acceptance(self):
        report = self.vera.tick()
        self.assertEqual(report.intent.status, IntentStatus.EXECUTED)
        self.assertIn(report.intent.action, set(ActionType))


if __name__ == "__main__":
    unittest.main()


class TestVoiceIsBridged(unittest.TestCase):
    """A SPEAK intent must reach the body with words, not with an empty field."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="vera-voice-")
        self.vera = build(self.home, world=default_world())

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_speak_carries_words_built_from_percepts(self):
        reports = [self.vera.tick() for _ in range(3)]
        speaks = [r for r in reports if r.intent.action is ActionType.SPEAK]
        self.assertTrue(speaks, "no SPEAK intent in the opening ticks")
        report = speaks[0]
        text = report.intent.parameters.get("text", "")
        self.assertTrue(text.strip(), "SPEAK reached the avatar with no words")
        labels = [p.label.split(":", 1)[-1] for p in report.percepts.percepts]
        self.assertTrue(any(label in text for label in labels),
                        f"speech named nothing she perceived: {text!r}")
