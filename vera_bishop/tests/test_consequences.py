"""Consequences: the room can say no, and what she learns from it survives."""
from __future__ import annotations

import shutil
import tempfile
import unittest

from vera_bishop import build
from vera_bishop.bark.contracts import ActionType, BodyState, Intent, Percept, PerceptSet, SenseName
from vera_bishop.branches.action.executive import Executive
from vera_bishop.branches.learning.reinforcement import Reinforcement
from vera_bishop.sandbox.world import Thing, default_world


class TestWorldConsequences(unittest.TestCase):
    def setUp(self):
        self.world = default_world()

    def test_hot_tea_burns_and_the_cup_stays(self):
        outcome = self.world.apply(Intent(ActionType.CONSUME, target="tea"), BodyState())
        self.assertIsNotNone(outcome)
        self.assertEqual(outcome.kind, "burn")
        self.assertGreater(outcome.harm, 0.0)
        self.assertLess(outcome.energy_delta, 0.0)
        self.assertIn("too hot", outcome.detail)
        self.assertEqual([s.label for s in self.world.substances], ["tea"])

    def test_cool_tea_is_drunk_and_removed(self):
        self.world.substances[0].temperature = 0.6
        outcome = self.world.apply(Intent(ActionType.CONSUME, target="tea"), BodyState())
        self.assertEqual(outcome.kind, "nourished")
        self.assertGreater(outcome.energy_delta, 0.0)
        self.assertEqual(self.world.substances, [])

    def test_bitter_substance_is_a_negative_outcome(self):
        self.world.substances[0].temperature = 0.6
        self.world.substances[0].bitter = 0.9
        outcome = self.world.apply(Intent(ActionType.CONSUME, target="tea"), BodyState())
        self.assertEqual(outcome.kind, "bitter")
        self.assertLess(outcome.energy_delta, 0.0)
        self.assertEqual(self.world.substances, [])

    def test_hot_kettle_hurts_the_wrist(self):
        outcome = self.world.apply(Intent(ActionType.TOUCH, target="kettle"), BodyState())
        self.assertEqual(outcome.kind, "burn")
        self.assertEqual(outcome.joint, "wrist_r")
        self.assertGreater(outcome.harm, 0.0)

    def test_sharp_knife_cuts_and_names_a_joint(self):
        outcome = self.world.apply(Intent(ActionType.TOUCH, target="knife"), BodyState())
        self.assertEqual(outcome.kind, "cut")
        self.assertEqual(outcome.joint, "wrist_r")
        self.assertGreater(outcome.harm, 0.0)

    def test_plain_contact_does_not_hurt(self):
        outcome = self.world.apply(Intent(ActionType.TOUCH, target="window_frame"), BodyState())
        self.assertEqual(outcome.kind, "contact")
        self.assertEqual(outcome.harm, 0.0)
        self.assertIsNone(outcome.joint)

    def test_touching_a_non_solid_thing_is_not_a_contact(self):
        outcome = self.world.apply(Intent(ActionType.TOUCH, target="lamp"), BodyState())
        self.assertEqual(outcome.detail, "nothing within reach")

    def test_hot_things_cool(self):
        self.world.advance()
        self.assertLess(self.world.substances[0].temperature, 0.92)
        self.assertGreaterEqual(self.world.substances[0].temperature, 0.5)

    def test_cold_things_are_not_warmed_by_the_cooling_step(self):
        self.world.substances[0].temperature = 0.2
        self.world.advance()
        self.assertEqual(self.world.substances[0].temperature, 0.2)


class TestLearningChangesBehaviour(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="vera-consequence-")
        self.vera = build(self.home, world=default_world())

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_a_burn_is_learned_on_the_first_trial(self):
        for _ in range(8):
            self.vera.tick()
        burns = [r for r in self.vera.reports
                 if r.result and r.result.harm and r.intent.target == "tea"]
        self.assertTrue(burns, "the hot tea never burned her")
        self.assertEqual(burns[0].result.detail, "sipped tea while it was too hot; it burned")
        self.assertLess(self.vera.reinforcement.estimate("consume", "tea"), 0.4)
        # The cup stays, but the lesson is enough to leave it alone.
        self.assertEqual([s.label for s in self.vera.world.substances], ["tea"])
        consumes = [r for r in self.vera.reports if r.intent.action is ActionType.CONSUME]
        self.assertEqual(len(consumes), 1)

    def test_a_cut_reaches_the_anatomy(self):
        for _ in range(20):
            self.vera.tick()
        injuries = [injury for report in self.vera.reports
                    if report.result is not None for injury in report.result.injuries]
        self.assertTrue(injuries, "the knife never produced an injury")
        self.assertTrue(any("wrist_r" in injury for injury in injuries))
        self.assertTrue(self.vera.avatar.anatomy.active())

    def test_the_lesson_survives_a_restart(self):
        for _ in range(6):
            self.vera.tick()
        learned = self.vera.reinforcement.estimate("consume", "tea")
        self.assertLess(learned, 0.4)
        second = build(self.home, world=default_world())
        self.assertAlmostEqual(second.reinforcement.estimate("consume", "tea"), learned, places=4)
        for _ in range(8):
            second.tick()
        self.assertFalse([r for r in second.reports
                          if r.intent.action is ActionType.CONSUME],
                         "a restored lesson did not stop her drinking the hot tea again")

    def test_executive_refuses_a_known_bad_consume(self):
        tea = Percept(sense=SenseName.TASTE, label="bitter:tea", salience=0.8,
                      confidence=0.9, features={"bitter": 0.4, "warmth": 0.9})
        intent = Executive(rooms={}).decide(
            tick=1,
            percepts=PerceptSet([tea], tick=1),
            attention=[tea],
            affect={"energy": 0.9, "caution": 0.2, "curiosity": 0.6, "sociability": 0.1},
            reliability={"consume@tea": 0.2},
        )
        self.assertIsNot(intent.action, ActionType.CONSUME)


class TestReinforcementPersistence(unittest.TestCase):
    def test_round_trip_keeps_every_estimate(self):
        with tempfile.TemporaryDirectory(prefix="vera-reinf-") as home:
            store = Reinforcement.open(home)
            store.observe("consume", "tea", 0.6, 0.0)
            store.observe("touch", "knife", 0.6, 0.0)
            store.save()
            reopened = Reinforcement.open(home)
            self.assertEqual(reopened.reliability, store.reliability)
            self.assertEqual(reopened.history, store.history)

    def test_unknown_format_is_refused(self):
        with self.assertRaises(ValueError):
            Reinforcement.from_dict({"version": 99})

    def test_without_a_home_nothing_is_written(self):
        store = Reinforcement()
        self.assertIsNone(store.save())
        self.assertEqual(store.reliability, {})


if __name__ == "__main__":
    unittest.main()
