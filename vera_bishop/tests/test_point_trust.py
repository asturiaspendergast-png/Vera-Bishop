"""Trust is a flag, not a feeling: a point is believed only while it is true.

The owner's rule for this pass, stated plainly:

* trust a remembered point only if its last known flag is ``true``;
* a point flagged ``false`` is never trusted;
* if a point was true and is later found false, the objection must be
  observable — she says it, and the flag stays false until she sees the thing
  again.

These tests hold each clause, including the negative ones: no objection from
across the room, no objection for a point that was never true, no goal to a
distrusted point, and no cue followed on the strength of a stale coordinate.
"""
from __future__ import annotations

import shutil
import tempfile
import unittest

from vera_bishop import build
from vera_bishop.bark.contracts import ActionType, Percept, PerceptSet, SenseName
from vera_bishop.branches.action.executive import Executive
from vera_bishop.branches.action.goals import GoalDerivation, GoalLedger
from vera_bishop.branches.memory.consolidation import Summary
from vera_bishop.branches.memory.points import (
    CHECK_RADIUS, DECEIVED, KNOWN_FALSE, KNOWN_TRUE, MAX_POINTS, REVERIFIED, PointLedger,
)
from vera_bishop.branches.memory.recollection import MemoryCue
from vera_bishop.sandbox.world import default_world

AFFECT = {"energy": 0.9, "caution": 0.2, "curiosity": 0.8, "sociability": 0.2,
          "threat": 0.0, "valence": 0.1, "arousal": 0.4}


def _summary(subject: str = "cat", support: int = 8, last_tick: int = 18) -> Summary:
    return Summary(
        subject=subject, support=support, first_tick=2, last_tick=last_tick,
        verbs=("saw",), evidence=("a", "b"), score=0.9,
        content=f"repeatedly saw: {subject} — {support} times",
        record_id="semantic-1",
    )


class TestPointFlags(unittest.TestCase):
    def test_a_seen_point_is_true_and_trusted(self):
        ledger = PointLedger()
        point = ledger.observe("sight:cat", (3.1, 2.0), tick=4)
        self.assertEqual(point.flag, "true")
        self.assertEqual(point.tags, [KNOWN_TRUE])
        self.assertEqual(ledger.trusted(), {"cat": (3.1, 2.0)})
        self.assertTrue(ledger.is_trusted("cat"))
        self.assertEqual(ledger.distrusted(), {})

    def test_a_false_point_is_not_trusted(self):
        ledger = PointLedger()
        ledger.observe("cat", (3.1, 2.0), tick=4)
        objection = ledger.falsify("cat", tick=9)
        self.assertIsNotNone(objection)
        self.assertEqual(ledger.get("cat").flag, "false")
        self.assertEqual(ledger.trusted(), {})
        self.assertFalse(ledger.is_trusted("cat"))
        self.assertIn(KNOWN_FALSE, ledger.get("cat").tags)

    def test_a_true_point_found_false_owes_an_objection(self):
        ledger = PointLedger()
        ledger.observe("cat", (3.1, 2.0), tick=4)
        objection = ledger.falsify("cat", tick=9)
        self.assertEqual(objection.subject, "cat")
        self.assertEqual((objection.x, objection.y), (3.1, 2.0))
        self.assertEqual(objection.was_tick, 4)
        self.assertEqual(objection.found_tick, 9)
        self.assertEqual(ledger.pending_objection(), objection)
        self.assertIn(DECEIVED, ledger.get("cat").tags)
        self.assertEqual(ledger.get("cat").falsifications, 1)

    def test_falsifying_an_untrusted_point_is_a_no_op(self):
        ledger = PointLedger()
        self.assertIsNone(ledger.falsify("cat", tick=1))
        ledger.observe("cat", (3.1, 2.0), tick=2)
        ledger.falsify("cat", tick=3)
        before = ledger.get("cat").to_dict()
        self.assertIsNone(ledger.falsify("cat", tick=4))
        self.assertEqual(ledger.get("cat").to_dict(), before)
        self.assertEqual(len(ledger.objections), 1)

    def test_absence_counts_only_underfoot(self):
        ledger = PointLedger()
        ledger.observe("cat", (3.1, 2.0), tick=2)
        self.assertEqual(ledger.check((3.1 + CHECK_RADIUS + 0.1, 2.0), set(), 3), [])
        self.assertTrue(ledger.is_trusted("cat"))
        found = ledger.check((3.1, 2.0), set(), 4)
        self.assertEqual([item.subject for item in found], ["cat"])
        self.assertFalse(ledger.is_trusted("cat"))

    def test_presence_underfoot_does_not_falsify(self):
        ledger = PointLedger()
        ledger.observe("cat", (3.1, 2.0), tick=2)
        self.assertEqual(ledger.check((3.1, 2.0), {"cat"}, 3), [])
        self.assertTrue(ledger.is_trusted("cat"))

    def test_seeing_it_again_trusts_the_new_point(self):
        ledger = PointLedger()
        ledger.observe("cat", (3.1, 2.0), tick=2)
        ledger.falsify("cat", tick=5)
        again = ledger.observe("cat", (4.0, 1.0), tick=8)
        self.assertTrue(again.trusted)
        self.assertEqual(ledger.trusted(), {"cat": (4.0, 1.0)})
        self.assertEqual(again.falsifications, 1, "history was rewritten")
        self.assertIn(REVERIFIED, again.tags)
        self.assertIn(DECEIVED, again.tags)

    def test_an_objection_is_said_once(self):
        ledger = PointLedger()
        ledger.observe("cat", (3.1, 2.0), tick=2)
        ledger.falsify("cat", tick=5)
        self.assertTrue(ledger.acknowledge(tick=7))
        self.assertIsNone(ledger.pending_objection())
        self.assertFalse(ledger.acknowledge(tick=8))
        self.assertEqual(ledger.objections[0].spoken_tick, 7)

    def test_a_restart_keeps_the_flag_and_the_pending_objection(self):
        home = tempfile.mkdtemp(prefix="vera-points-")
        self.addCleanup(shutil.rmtree, home, True)
        ledger = PointLedger()
        ledger.observe("cat", (3.1, 2.0), tick=2)
        ledger.falsify("cat", tick=5)
        ledger.save(home + "/points.json")

        again = PointLedger.open(home)
        self.assertEqual(again.get("cat").flag, "false")
        self.assertEqual(again.trusted(), {})
        self.assertEqual(again.pending_objection().found_tick, 5)
        self.assertIn(DECEIVED, again.get("cat").tags)

    def test_percepts_without_a_point_are_not_recorded(self):
        class Bare:
            label = "scent:tea"
            spatial = None

        ledger = PointLedger()
        self.assertEqual(ledger.observe_percepts([Bare()], tick=1), [])
        self.assertEqual(ledger.snapshot()["points"], 0)

    def test_the_ledger_is_bounded(self):
        ledger = PointLedger()
        for index in range(MAX_POINTS + 12):
            ledger.observe(f"thing{index}", (float(index), 0.0), tick=index)
        self.assertEqual(len(ledger.points), MAX_POINTS)
        self.assertNotIn("thing0", ledger.points)


class TestTrustedGoals(unittest.TestCase):
    def test_a_remembered_point_can_become_a_move_goal(self):
        ledger = GoalLedger()
        derivation = GoalDerivation()
        goal = derivation.derive(
            ledger, [_summary()], tick=20, visible={}, position=(0.0, 0.0),
            remembered={"cat": (3.1, 2.0)},
        )
        self.assertIsNotNone(goal)
        self.assertEqual(goal.action, "move")
        self.assertEqual(goal.target, "cat")
        self.assertTrue(derivation.last["remembered"])

    def test_a_point_with_no_true_flag_is_never_derived(self):
        ledger = GoalLedger()
        derivation = GoalDerivation()
        goal = derivation.derive(
            ledger, [_summary()], tick=20, visible={}, position=(0.0, 0.0),
            remembered={},
        )
        self.assertIsNone(goal)
        self.assertEqual(derivation.last["reason"], "no qualifying summary")

    def test_a_false_point_is_never_derived(self):
        points = PointLedger()
        points.observe("cat", (3.1, 2.0), tick=10)
        points.falsify("cat", tick=12)
        ledger = GoalLedger()
        goal = GoalDerivation().derive(
            ledger, [_summary()], tick=20, visible={}, position=(0.0, 0.0),
            remembered=points.trusted(),
        )
        self.assertIsNone(goal)

    def test_standing_on_the_point_is_not_a_goal(self):
        ledger = GoalLedger()
        goal = GoalDerivation().derive(
            ledger, [_summary()], tick=20, visible={}, position=(3.1, 2.0),
            remembered={"cat": (3.1, 2.0)},
        )
        self.assertIsNone(goal)

    def test_a_move_goal_is_due_only_with_a_trusted_point(self):
        ledger = GoalLedger()
        goal = ledger.add("check the cat", source="test", action="move",
                          target="cat", tick=1, ttl=50)
        self.assertIsNotNone(goal)
        self.assertIsNone(ledger.due(2, energy=0.9, visible={}, position=(0.0, 0.0)))
        due = ledger.due(2, energy=0.9, visible={}, position=(0.0, 0.0),
                         remembered={"cat": (3.1, 2.0)})
        self.assertEqual(due.goal_id, goal.goal_id)

    def test_a_goal_to_a_point_that_lied_is_abandoned(self):
        ledger = GoalLedger()
        goal = ledger.add("check the cat", source="test", action="move",
                          target="cat", tick=1, ttl=50)
        result = ledger.advance(3, position=(3.1, 2.0), visible={},
                                remembered={}, missing={"cat"})
        self.assertIn(goal.goal_id, result["abandoned"])
        self.assertEqual(ledger.get(goal.goal_id).status, "abandoned")

    def test_the_executive_ignores_a_cue_for_an_untrusted_point(self):
        executive = Executive(rooms={"hearth": (0.0, 0.0)})
        cue = MemoryCue(subject="bread", point=(0.9, 1.4), sightings=3)
        intent = executive.decide(
            tick=1,
            percepts=PerceptSet([Percept(SenseName.SIGHT, "lamp", spatial=(0.5, 0.4))]),
            attention=[],
            affect=dict(AFFECT),
            body_position=(5.0, 5.0),
            cues=[cue],
            remembered={},
        )
        self.assertFalse(intent.reason.startswith("memory:"), intent.reason)

    def test_the_executive_follows_a_trusted_cue(self):
        executive = Executive(rooms={"hearth": (0.0, 0.0)})
        cue = MemoryCue(subject="bread", point=(0.9, 1.4), sightings=3)
        intent = executive.decide(
            tick=1,
            percepts=PerceptSet([Percept(SenseName.SIGHT, "lamp", spatial=(0.5, 0.4))]),
            attention=[],
            affect=dict(AFFECT),
            body_position=(5.0, 5.0),
            cues=[cue],
            remembered={"bread": (0.9, 1.4)},
        )
        self.assertEqual(intent.action, ActionType.MOVE)
        self.assertEqual(intent.target, "bread")
        self.assertTrue(intent.reason.startswith("memory:"), intent.reason)


class TestDeceptionInTheLoop(unittest.TestCase):
    def setUp(self) -> None:
        self.homes: list[str] = []

    def tearDown(self) -> None:
        for home in self.homes:
            shutil.rmtree(home, ignore_errors=True)

    def _home(self) -> str:
        home = tempfile.mkdtemp(prefix="vera-trust-")
        self.homes.append(home)
        return home

    def _loop(self):
        home = self._home()
        return home, build(home, world=default_world())

    def test_she_objects_when_a_trusted_point_is_empty(self):
        _home, vera = self._loop()
        vera.tick()
        cat = vera.points.get("cat")
        self.assertIsNotNone(cat)
        self.assertTrue(cat.trusted)

        # The cat leaves while she is not looking; she walks to where it was.
        vera.world.things = [thing for thing in vera.world.things if thing.label != "cat"]
        vera.body.x, vera.body.y = cat.x, cat.y
        reports = vera.run(10)
        objections = [report for report in reports if report.intent.target == "deception"]
        self.assertTrue(objections, "she never objected to the empty point")
        spoken = objections[0]
        self.assertEqual(spoken.intent.action, ActionType.SPEAK)
        self.assertIn("was there when I last looked", spoken.intent.parameters["text"])
        self.assertIn("cat", spoken.intent.parameters["text"])
        self.assertEqual(vera.points.get("cat").flag, "false")
        self.assertFalse(vera.points.is_trusted("cat"))
        self.assertIsNone(vera.state()["points"]["pending"], "the objection was not acknowledged")
        self.assertEqual(vera.state()["points"]["objections"], 1)

    def test_no_objection_from_across_the_room(self):
        _home, vera = self._loop()
        vera.tick()
        cat = vera.points.get("cat")
        vera.world.things = [thing for thing in vera.world.things if thing.label != "cat"]
        vera.body.x, vera.body.y = cat.x + 2.0, cat.y
        reports = vera.run(10)
        self.assertFalse([r for r in reports if r.intent.target == "deception"])
        self.assertTrue(vera.points.is_trusted("cat"))

    def test_the_flag_survives_a_restart_and_blocks_the_goal(self):
        home, vera = self._loop()
        vera.tick()
        cat = vera.points.get("cat")
        vera.world.things = [thing for thing in vera.world.things if thing.label != "cat"]
        vera.body.x, vera.body.y = cat.x, cat.y
        vera.run(3)

        again = build(home, world=default_world())
        self.assertEqual(again.points.get("cat").flag, "false")
        self.assertEqual(again.points.trusted().get("cat"), None)
        self.assertIn(DECEIVED, again.points.get("cat").tags)

        goal = GoalDerivation().derive(
            GoalLedger(), [_summary()], tick=again.tick_count,
            visible={}, position=(0.0, 0.0),
            remembered=again.points.trusted(),
        )
        self.assertIsNone(goal)

    def test_a_default_run_raises_no_false_objection(self):
        _home, vera = self._loop()
        vera.run(40)
        self.assertEqual(vera.points.snapshot()["distrusted"], [])
        self.assertEqual(vera.points.snapshot()["objections"], 0)


if __name__ == "__main__":
    unittest.main()
