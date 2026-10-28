"""The three recovered behaviours, and the summary that changes a choice."""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from vera_bishop import build
from vera_bishop.bark.contracts import ActionType, Percept, PerceptSet, SenseName
from vera_bishop.branches.action.executive import Executive
from vera_bishop.branches.cognition.association import AssociationMemory
from vera_bishop.branches.cognition.contradiction import ContradictionLog
from vera_bishop.branches.cognition.mobius import ClaimStatus, MobiusCircuit, Verdict, gate
from vera_bishop.branches.expression.voice import Voice
from vera_bishop.branches.learning.adaptation import Adaptation
from vera_bishop.sandbox.world import default_world


def _percept(label: str, *, salience: float = 0.6, x: float = 3.0, y: float = 2.0,
             sense: SenseName = SenseName.SIGHT) -> Percept:
    return Percept(sense=sense, label=label, salience=salience, spatial=(x, y))


class TestAdaptation(unittest.TestCase):
    def test_harm_lowers_exploration_and_raises_confidence(self):
        store = Adaptation()
        before = store.value()
        record = store.observe(tick=1, harm=8.0)
        self.assertEqual(record["source"], "harm")
        self.assertLess(store.value(), before)
        self.assertGreater(store.parameters["exploration"].confidence, 0.5)

    def test_a_hard_impact_is_a_larger_lesson(self):
        soft, hard = Adaptation(), Adaptation()
        soft.observe(tick=1, harm=8.0)
        hard.observe(tick=1, harm=60.0)
        self.assertLess(hard.value(), soft.value())

    def test_the_same_tick_is_applied_once(self):
        store = Adaptation()
        store.observe(tick=4, harm=8.0)
        value = store.value()
        self.assertIsNone(store.observe(tick=4, harm=60.0))
        self.assertEqual(store.value(), value)

    def test_values_stay_bounded_under_absurd_input(self):
        store = Adaptation()
        for tick in range(1, 40):
            store.observe(tick=tick, harm=10**9)
        self.assertGreaterEqual(store.value(), 0.05)
        self.assertLessEqual(store.value(), 0.95)

    def test_a_failure_without_harm_does_not_lower_exploration(self):
        store = Adaptation()
        before = store.value()
        store.observe(tick=1, harm=0.0, ok=False)
        self.assertEqual(store.value(), before)

    def test_round_trip_and_bad_version(self):
        with tempfile.TemporaryDirectory(prefix="vera-adapt-") as home:
            store = Adaptation.open(home)
            store.observe(tick=1, harm=60.0)
            expected = store.values()
            reopened = Adaptation.open(home)
            self.assertEqual(reopened.values(), expected)
            self.assertEqual(reopened.last_tick, 1)
            with self.assertRaises(ValueError):
                Adaptation.from_dict({"version": 99})

    def test_the_loop_restores_what_it_learned(self):
        home = tempfile.mkdtemp(prefix="vera-adapt-loop-")
        try:
            vera = build(home, world=default_world())
            for _ in range(8):
                vera.tick()
            learned = vera.adaptation.values()
            self.assertLess(learned["exploration"], 0.55)
            second = build(home, world=default_world())
            self.assertEqual(second.adaptation.values(), learned)
            report = second.tick()
            self.assertIn("adaptation", report.mobius)
            self.assertIn("exploration", report.mobius["adaptation"]["parameters"])
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def test_executive_moves_at_high_exploration_and_holds_at_low(self):
        percept = _percept("cat", salience=0.8)
        percepts = PerceptSet([percept], tick=1)
        affect = {"energy": 0.9, "caution": 0.2, "curiosity": 0.5, "sociability": 0.1}
        high = Executive(rooms={}).decide(
            tick=1, percepts=percepts, attention=[percept], affect=affect,
            body_position=(0.0, 0.0), adaptation={"exploration": 0.9},
        )
        low = Executive(rooms={}).decide(
            tick=1, percepts=percepts, attention=[percept], affect=affect,
            body_position=(0.0, 0.0), adaptation={"exploration": 0.1},
        )
        self.assertIs(high.action, ActionType.MOVE)
        self.assertIsNot(low.action, ActionType.MOVE)


class TestContradiction(unittest.TestCase):
    @staticmethod
    def _verdict(status: ClaimStatus, claim: str = "clear") -> Verdict:
        return Verdict(claim, False, True, status)

    def test_a_conflict_opens_and_a_repeated_tick_does_not_double_count(self):
        log = ContradictionLog()
        opened = log.observe(self._verdict(ClaimStatus.CONFLICTED), 1)
        self.assertIsNotNone(opened)
        self.assertTrue(log.is_open("clear"))
        self.assertEqual(log.open["clear"].count, 1)
        self.assertIsNone(log.observe(self._verdict(ClaimStatus.CONFLICTED), 1))
        self.assertEqual(log.open["clear"].count, 1)
        log.observe(self._verdict(ClaimStatus.CONFLICTED), 2)
        self.assertEqual(log.open["clear"].count, 2)

    def test_verified_twice_closes_it(self):
        log = ContradictionLog(resolve_after=2)
        log.observe(self._verdict(ClaimStatus.CONFLICTED), 1)
        log.observe(self._verdict(ClaimStatus.VERIFIED), 2)
        self.assertTrue(log.is_open("clear"))
        log.observe(self._verdict(ClaimStatus.VERIFIED), 3)
        self.assertFalse(log.is_open("clear"))
        self.assertEqual(len(log.closed), 1)

    def test_an_empty_claim_is_ignored(self):
        log = ContradictionLog()
        self.assertIsNone(log.observe(self._verdict(ClaimStatus.CONFLICTED, claim=""), 1))
        self.assertEqual(len(log), 0)

    def test_open_conflicts_survive_a_restart(self):
        with tempfile.TemporaryDirectory(prefix="vera-conflict-") as home:
            log = ContradictionLog.open_log(home)
            log.observe(self._verdict(ClaimStatus.CONFLICTED), 3)
            reopened = ContradictionLog.open_log(home)
            self.assertTrue(reopened.is_open("clear"))
            self.assertEqual(reopened.last_tick, 3)
            with self.assertRaises(ValueError):
                ContradictionLog.from_dict({"version": 99})

    def test_executive_refuses_an_open_claim_and_otherwise_looks(self):
        percept = _percept("cat", salience=0.5)
        percepts = PerceptSet([percept], tick=1)
        affect = {"energy": 0.9, "caution": 0.3, "curiosity": 0.5, "sociability": 0.2}
        verdict = self._verdict(ClaimStatus.CONFLICTED)
        refusal = Executive(rooms={}).decide(
            tick=1, percepts=percepts, attention=[percept], affect=affect,
            verdict=verdict, conflicts={"clear"},
        )
        look = Executive(rooms={}).decide(
            tick=1, percepts=percepts, attention=[percept], affect=affect,
            verdict=verdict, conflicts=set(),
        )
        self.assertIs(refusal.action, ActionType.SPEAK)
        self.assertEqual(refusal.target, "contradiction")
        self.assertIs(look.action, ActionType.LOOK)
        text = Voice().say(refusal, percepts, affect)
        self.assertIn("two ways", text)
        self.assertIn("will not act", text)

    def test_an_open_conflict_survives_a_build_restart(self):
        home = tempfile.mkdtemp(prefix="vera-conflict-restart-")
        try:
            vera = build(home, world=default_world())
            vera.circuit = MobiusCircuit(
                [gate("clear", "and", "energy_ok", "path_visible")], claim="clear")
            vera.tick()
            vera.body.energy = 0.10
            vera.tick()
            self.assertTrue(vera.contradictions.is_open("clear"))
            second = build(home, world=default_world())
            self.assertTrue(second.contradictions.is_open("clear"))
            self.assertEqual(second.state()["contradictions"]["open"], 1)
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def test_an_open_conflict_reaches_the_real_tick(self):
        home = tempfile.mkdtemp(prefix="vera-conflict-loop-")
        try:
            vera = build(home, world=default_world())
            vera.circuit = MobiusCircuit(
                [gate("clear", "and", "energy_ok", "path_visible")], claim="clear")
            reports = [vera.tick()]
            for _ in range(3):
                vera.body.energy = 0.10
                reports.append(vera.tick())
            conflict = reports[1]
            self.assertIs(conflict.intent.action, ActionType.SPEAK)
            self.assertEqual(conflict.intent.target, "contradiction")
            self.assertIn("two ways", conflict.intent.parameters.get("text", ""))
            self.assertEqual(conflict.mobius["contradictions"]["open"], 1)
            # The next verified traversal is still refused; the second closes it.
            self.assertIs(reports[2].intent.action, ActionType.SPEAK)
            self.assertEqual(reports[2].mobius["contradictions"]["open"], 1)
            self.assertEqual(reports[3].mobius["contradictions"]["open"], 0)
            self.assertEqual(reports[3].mobius["contradictions"]["closed"], 1)
        finally:
            shutil.rmtree(home, ignore_errors=True)


class TestAssociation(unittest.TestCase):
    def test_a_burn_links_the_subject_and_duplicate_tick_does_not_count(self):
        store = AssociationMemory()
        store.observe_tick(1, ["tea"], "burn")
        self.assertEqual(store.warning_for("tea"), "burn")
        self.assertEqual(store.links[("tea", "burn")].count, 1)
        self.assertEqual(store.observe_tick(1, ["tea"], "burn"), [])
        self.assertEqual(store.links[("tea", "burn")].count, 1)

    def test_a_positive_outcome_is_not_a_warning(self):
        store = AssociationMemory()
        store.observe_tick(1, ["tea"], "nourished")
        self.assertIsNone(store.warning_for("tea"))
        self.assertEqual(store.warnings(), {})

    def test_empty_inputs_and_bad_version(self):
        store = AssociationMemory()
        self.assertEqual(store.observe_tick(1, [], "burn"), [])
        self.assertEqual(store.observe_tick(2, ["tea"], ""), [])
        with self.assertRaises(ValueError):
            AssociationMemory.from_dict({"version": 99})

    def test_warnings_survive_a_restart(self):
        with tempfile.TemporaryDirectory(prefix="vera-assoc-") as home:
            store = AssociationMemory.open(home)
            store.observe_tick(1, ["tea"], "burn")
            store.observe_tick(2, ["knife"], "cut")
            reopened = AssociationMemory.open(home)
            self.assertEqual(reopened.warning_for("tea"), "burn")
            self.assertEqual(reopened.warning_for("knife"), "cut")
            self.assertEqual(reopened.last_tick, 2)

    def test_executive_warns_only_when_the_link_exists(self):
        percept = _percept("kettle", salience=0.8)
        percepts = PerceptSet([percept], tick=1)
        affect = {"energy": 0.9, "caution": 0.4, "curiosity": 0.2, "sociability": 0.1}
        warned = Executive(rooms={}).decide(
            tick=1, percepts=percepts, attention=[percept], affect=affect,
            associations={"kettle": "burn"},
        )
        quiet = Executive(rooms={}).decide(
            tick=1, percepts=percepts, attention=[percept], affect=affect,
        )
        self.assertIs(warned.action, ActionType.SPEAK)
        self.assertEqual(warned.target, "warning")
        self.assertIsNot(quiet.action, ActionType.SPEAK)
        text = Voice().say(warned, percepts, affect)
        self.assertIn("kettle", text)
        self.assertIn("burned", text)

    def test_a_burn_warns_in_the_real_tick(self):
        home = tempfile.mkdtemp(prefix="vera-assoc-loop-")
        try:
            vera = build(home, world=default_world())
            reports = [vera.tick() for _ in range(10)]
            warnings = [r for r in reports
                        if r.intent.action is ActionType.SPEAK and r.intent.target == "warning"]
            self.assertTrue(warnings, "no warning followed a burn")
            self.assertIn("burned", warnings[0].intent.parameters.get("text", ""))
            self.assertEqual(vera.association.warning_for("tea"), "burn")
            self.assertGreaterEqual(vera.association.links[("tea", "burn")].count, 1)
            restarted = build(home, world=default_world())
            self.assertEqual(restarted.association.warning_for("tea"), "burn")
            again = [restarted.tick() for _ in range(10)]
            self.assertTrue([r for r in again
                             if r.intent.action is ActionType.SPEAK
                             and r.intent.target == "warning"],
                            "the restored association did not warn again")
        finally:
            shutil.rmtree(home, ignore_errors=True)


class TestKnownSummaryChangesChoice(unittest.TestCase):
    def test_a_consolidated_subject_is_not_a_destination(self):
        lamp = _percept("lamp", salience=0.9, x=3.0, y=2.0)
        cat = _percept("cat", salience=0.5, x=3.0, y=1.0)
        percepts = PerceptSet([lamp, cat], tick=1)
        affect = {"energy": 0.9, "caution": 0.2, "curiosity": 0.5, "sociability": 0.1}
        plain = Executive(rooms={}).decide(
            tick=1, percepts=percepts, attention=[lamp, cat], affect=affect,
            body_position=(0.0, 0.0), known=set(),
        )
        informed = Executive(rooms={}).decide(
            tick=1, percepts=percepts, attention=[lamp, cat], affect=affect,
            body_position=(0.0, 0.0), known={"lamp"},
        )
        self.assertEqual(plain.target, "lamp")
        self.assertEqual(informed.target, "cat")
        self.assertIs(plain.action, ActionType.MOVE)
        self.assertIs(informed.action, ActionType.MOVE)

    def test_a_real_summary_changes_the_choice(self):
        home = tempfile.mkdtemp(prefix="vera-known-real-")
        try:
            vera = build(home, world=default_world())
            for _ in range(13):
                vera.tick()
            known = vera.known_subjects()
            self.assertTrue(known)
            familiar = sorted(known)[0]
            subject = _percept(familiar, salience=0.9, x=3.0, y=2.0)
            stranger = _percept("spoon", salience=0.4, x=3.0, y=1.0)
            percepts = PerceptSet([subject, stranger], tick=1)
            affect = {"energy": 0.9, "caution": 0.2, "curiosity": 0.5, "sociability": 0.1}
            plain = Executive(rooms={}).decide(
                tick=1, percepts=percepts, attention=[subject, stranger], affect=affect,
                body_position=(0.0, 0.0), known=set(),
            )
            informed = Executive(rooms={}).decide(
                tick=1, percepts=percepts, attention=[subject, stranger], affect=affect,
                body_position=(0.0, 0.0), known=known,
            )
            self.assertEqual(plain.target, familiar)
            self.assertEqual(informed.target, "spoon")
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def test_the_tick_actually_passes_consolidated_subjects_to_the_decision(self):
        home = tempfile.mkdtemp(prefix="vera-known-")
        try:
            vera = build(home, world=default_world())
            reports = [vera.tick() for _ in range(13)]
            known = vera.known_subjects()
            self.assertTrue(known, "no consolidated subject reached the tick")
            # The summary is written at tick 12; the next tick is the first
            # decision that can use it, so tick 13 carries the known count.
            self.assertTrue([r for r in reports
                             if r.mobius["memory"]["consolidation"]["last"]])
            self.assertGreater(reports[12].mobius["known"]["count"], 0)
            self.assertTrue(set(reports[12].mobius["known"]["subjects"]) <= known)
        finally:
            shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
