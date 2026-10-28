"""Intentions that come from her own memory.

Consolidation already turned repetition into a summary, and the executive
already used those summaries to stop treating a familiar thing as a
destination. What was missing was an intention: nothing ever asked her to *do*
anything with what she had learned, so a default run reacted and never pursued.

These tests hold the new path to its narrow rules:

* one intention per tick at most, only for a summary that is recent, supported
  and visible now, with the ledger's three open slots as the hard bound;
* event labels (``warning``, ``memory``) and namespaced labels (``room:window``)
  are never targets, and a used subject cools down instead of repeating;
* a default loop forms a consolidation-sourced goal and acts on it, while a
  loop built with ``derive_goals=False`` forms none and reacts as before;
* the goal and the derivation clock survive a restart, and the goal is still
  pursued afterwards;
* a lost goal write is re-derived from the persisted summaries on the next
  tick, so the crash window after the body commit degrades to a one-tick delay
  rather than a silent drop.
"""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from vera_bishop import build
from vera_bishop.branches.action.goals import GoalDerivation, GoalLedger


def summary(subject: str, support: int, last_tick: int) -> SimpleNamespace:
    return SimpleNamespace(subject=subject, support=support, last_tick=last_tick)


class DerivationTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.homes: list[str] = []

    def tearDown(self) -> None:
        for home in self.homes:
            shutil.rmtree(home, ignore_errors=True)

    def _home(self) -> str:
        home = tempfile.mkdtemp(prefix="vera-derive-")
        self.homes.append(home)
        return home

    def _loop(self, home: str | None = None, **kwargs):
        return build(home or self._home(), **kwargs)


class TestTheSelectionRule(DerivationTestCase):
    def test_a_supported_recent_visible_subject_becomes_one_goal(self):
        ledger = GoalLedger()
        engine = GoalDerivation()
        goal = engine.derive(
            ledger, [summary("lamp", 9, 10), summary("cat", 12, 10)],
            tick=12, visible={"lamp": (2.0, 1.0), "cat": (0.9, 1.0)},
            position=(1.0, 1.0),
        )
        self.assertIsNotNone(goal)
        self.assertEqual(goal.target, "cat", "support should win the tie-break")
        self.assertEqual(goal.source, "consolidation")
        self.assertEqual(goal.action, "look", "0.1 away is within reach")
        self.assertEqual(ledger.derived, {"cat": 12})
        self.assertEqual(engine.last["subject"], "cat")

    def test_only_one_intention_is_derived_per_tick(self):
        ledger = GoalLedger()
        engine = GoalDerivation()
        visible = {"lamp": (2.0, 1.0), "cat": (2.0, 2.0)}
        first = engine.derive(ledger, [summary("lamp", 9, 10), summary("cat", 12, 10)],
                              tick=12, visible=visible, position=(1.0, 1.0))
        second = engine.derive(ledger, [summary("lamp", 9, 10), summary("cat", 12, 10)],
                               tick=13, visible=visible, position=(1.0, 1.0))
        self.assertNotEqual(first.target, second.target)
        self.assertEqual(len(ledger.open_goals()), 2)

    def test_the_ledger_bound_is_final(self):
        ledger = GoalLedger()
        for name in ("coin", "kettle", "door"):
            ledger.add(f"watch {name}", source="host", action="look", target=name, tick=0)
        engine = GoalDerivation()
        self.assertIsNone(engine.derive(
            ledger, [summary("lamp", 20, 10)], tick=12,
            visible={"lamp": (2.0, 1.0)}, position=(1.0, 1.0)))
        self.assertEqual(engine.last["reason"], "ledger full")

    def test_old_or_unseen_or_unsupported_subjects_are_refused(self):
        cases = [
            ("stale", [summary("lamp", 20, -100)], {"lamp": (2.0, 1.0)}, "no qualifying"),
            ("invisible", [summary("lamp", 20, 10)], {}, "no qualifying"),
            ("thin", [summary("lamp", 2, 10)], {"lamp": (2.0, 1.0)}, "no qualifying"),
        ]
        for label, summaries, visible, reason in cases:
            with self.subTest(label):
                engine = GoalDerivation()
                self.assertIsNone(engine.derive(
                    GoalLedger(), summaries, tick=12, visible=visible,
                    position=(1.0, 1.0)))
                self.assertIn(reason, engine.last["reason"])

    def test_event_and_namespaced_labels_are_never_targets(self):
        engine = GoalDerivation()
        goals = engine.derive(
            GoalLedger(),
            [summary("warning", 30, 10), summary("memory", 30, 10),
             summary("room:window", 30, 10)],
            tick=12,
            visible={"warning": None, "memory": None, "room:window": (4.0, 4.0)},
            position=(1.0, 1.0),
        )
        self.assertIsNone(goals)
        self.assertEqual(engine.last["reason"], "no qualifying summary")

    def test_a_used_subject_cools_down_rather_than_repeating(self):
        ledger = GoalLedger()
        engine = GoalDerivation(cooldown=30)
        visible = {"lamp": (3.0, 1.0)}
        first = engine.derive(ledger, [summary("lamp", 9, 10)], tick=12,
                              visible=visible, position=(1.0, 1.0))
        self.assertIsNotNone(first)
        first.status = "done"
        self.assertIsNone(engine.derive(ledger, [summary("lamp", 9, 12)], tick=13,
                                        visible=visible, position=(1.0, 1.0)))
        again = engine.derive(ledger, [summary("lamp", 9, 40)], tick=42,
                              visible=visible, position=(1.0, 1.0))
        self.assertIsNotNone(again, "the cooldown should expire on the tick clock")


class TestTheDefaultRun(DerivationTestCase):
    def test_a_default_run_forms_and_pursues_a_goal_from_memory(self):
        vera = self._loop()
        reasoned = []
        for _ in range(20):
            report = vera.tick()
            if (report.intent.parameters or {}).get("goal"):
                reasoned.append((report.tick, report.intent.reason))
        self.assertTrue(vera.consolidation.summaries, "no summary formed in 20 ticks")
        derived = [g for g in vera.goals.goals if g.source == "consolidation"]
        self.assertTrue(derived, "memory produced summaries but no intention")
        self.assertTrue(reasoned, "a derived goal never reached an action")
        self.assertTrue(any("source consolidation" in reason for _, reason in reasoned))
        self.assertEqual(vera.state()["goals"]["derived"][derived[0].target],
                         derived[0].created_tick)

    def test_turning_derivation_off_restores_the_reactive_run(self):
        active = self._loop()
        reactive = self._loop(derive_goals=False)
        streams = [[], []]
        for _ in range(20):
            streams[0].append(active.tick().intent.reason)
            streams[1].append(reactive.tick().intent.reason)
        self.assertFalse([g for g in reactive.goals.goals if g.source == "consolidation"])
        self.assertEqual(reactive.goals.snapshot()["counts"]["open"], 0)
        self.assertNotEqual(streams[0], streams[1],
                            "derivation changed nothing, so the default is not using it")


class TestDurability(DerivationTestCase):
    def test_a_derived_goal_survives_a_restart_and_still_steers(self):
        home = self._home()
        first = self._loop(home)
        for _ in range(14):
            first.tick()
        derived = next((g for g in first.goals.goals if g.source == "consolidation"), None)
        self.assertIsNotNone(derived, "no derived goal by tick 14")
        goal_id, deadline = derived.goal_id, derived.deadline_tick
        subject = derived.target

        second = build(home)
        restored = second.goals.get(goal_id)
        if restored is not None:
            self.assertEqual(restored.deadline_tick, deadline)
            self.assertEqual(restored.source, "consolidation")
        self.assertEqual(second.state()["goals"]["derived"].get(subject),
                         derived.created_tick,
                         "the derivation clock did not survive the restart")

        pursued = []
        for _ in range(6):
            report = second.tick()
            if (report.intent.parameters or {}).get("goal"):
                pursued.append(report.intent.reason)
        self.assertTrue(pursued, "no goal was pursued after the restart")
        self.assertTrue(any("source consolidation" in reason for reason in pursued))

    def test_a_lost_goal_write_is_rederived_not_silently_dropped(self):
        home = self._home()
        vera = self._loop(home)
        for _ in range(11):
            vera.tick()
        saved = (Path(home) / "intentions.json").read_bytes()

        vera.tick()  # tick 12: consolidation writes summaries, derivation adds a goal
        self.assertTrue([g for g in vera.goals.goals if g.created_tick == 12],
                        "tick 12 derived nothing, so the fixture proves nothing")

        # Simulate the crash between the body commit and the goal save: the
        # summaries are on disk, the intention that went with them is not.
        (Path(home) / "intentions.json").write_bytes(saved)
        again = build(home)
        self.assertEqual([g for g in again.goals.goals if g.created_tick == 12], [])

        report = again.tick()  # tick 13 re-derives from the persisted summaries
        rederived = [g for g in again.goals.goals if g.created_tick == 13]
        self.assertTrue(rederived, "the lost intention was never re-proposed")
        self.assertEqual(rederived[0].source, "consolidation")
        self.assertEqual(report.tick, 13)

        pursued = []
        for _ in range(4):
            tick = again.tick()
            if (tick.intent.parameters or {}).get("goal"):
                pursued.append(tick.intent.reason)
        self.assertTrue(pursued, "the re-derived intention was never acted on")

    def test_advancing_the_same_tick_twice_counts_progress_once(self):
        ledger = GoalLedger()
        goal = ledger.add("watch the coin", source="host", action="move",
                          target="coin", tick=1, ttl=10)
        visible = {"coin": (4.0, 1.0)}
        ledger.advance(5, position=(1.0, 1.0), visible=visible, pursued=goal.goal_id)
        ledger.advance(5, position=(1.0, 1.0), visible=visible, pursued=goal.goal_id)
        self.assertEqual(goal.progress, 1, "a replayed tick double-counted progress")
        ledger.advance(6, position=(1.0, 1.0), visible=visible, pursued=goal.goal_id)
        self.assertEqual(goal.progress, 2)


if __name__ == "__main__":
    unittest.main()
