"""Can she move it? These tests answer that with a position, not an opinion."""
from __future__ import annotations

import unittest

from vera_bishop.bark.contracts import ActionType, BodyState, Intent
from vera_bishop.branches.expression.avatar import ARRIVAL_RADIUS, AvatarController
from vera_bishop.branches.expression.voice import Voice
from vera_bishop.bark.contracts import Percept, PerceptSet, SenseName
from vera_bishop.sandbox.world import World, default_world


class TestMovement(unittest.TestCase):
    def setUp(self):
        self.world = default_world()
        self.body = BodyState(x=0.0, y=0.0, energy=0.9)
        self.avatar = AvatarController(locator=self.world.locate)

    def _move(self, x, y):
        return Intent(ActionType.MOVE, target="point", parameters={"x": x, "y": y})

    def test_arrives_at_a_target(self):
        target = self.world.locate("cat")
        self.assertIsNotNone(target)
        for _ in range(40):
            result = self.avatar.execute(self._move(*target), self.body)
            if result.arrived:
                break
        self.assertTrue(result.arrived, "she never reached the cat")
        self.assertLessEqual(self.body.distance_to(target), ARRIVAL_RADIUS + 1e-9)

    def test_cannot_arrive_in_one_step_from_far_away(self):
        result = self.avatar.execute(self._move(7.0, 7.0), self.body)
        self.assertFalse(result.arrived)
        self.assertTrue(result.ok)
        self.assertLess(self.body.distance_to((7.0, 7.0)), 10.0)

    def test_unknown_target_fails_cleanly(self):
        result = self.avatar.execute(Intent(ActionType.MOVE, target="nowhere"), self.body)
        self.assertFalse(result.ok)
        self.assertIn("no known location", result.detail)
        self.assertEqual((self.body.x, self.body.y), (0.0, 0.0))

    def test_bounds_are_respected(self):
        for _ in range(30):
            self.avatar.execute(self._move(100.0, 100.0), self.body)
        self.assertLessEqual(self.body.x, 8.0)
        self.assertLessEqual(self.body.y, 8.0)

    def test_moving_costs_energy_and_rest_returns_it(self):
        for _ in range(10):
            self.avatar.execute(self._move(7.0, 7.0), self.body)
        spent = self.body.energy
        self.assertLess(spent, 0.9)
        for _ in range(20):
            self.avatar.execute(Intent(ActionType.REST), self.body)
        self.assertGreater(self.body.energy, spent)

    def test_protocol_frame_is_what_godot_expects(self):
        intent = Intent(ActionType.MOVE, target="cat", parameters={"x": 3.0, "y": 2.0})
        frame = self.avatar.protocol_message(intent, self.body)
        for key in ("v", "op", "x", "y", "facing", "pose", "tx", "ty", "speed",
                    "bones", "face"):
            self.assertIn(key, frame)
        self.assertEqual(frame["op"], "move")
        # v2: the frame carries the body already solved, not just an intent.
        self.assertEqual(frame["v"], 2)
        self.assertEqual(len(frame["bones"]), 39)
        self.assertEqual(len(frame["face"]), 7)

    def test_speak_frame_carries_text(self):
        intent = Intent(ActionType.SPEAK, target="Tom", parameters={"text": "I'm here."})
        frame = self.avatar.protocol_message(intent, self.body)
        self.assertEqual(frame["text"], "I'm here.")


class TestVoice(unittest.TestCase):
    def test_says_only_what_was_perceived(self):
        percepts = PerceptSet(percepts=[
            Percept(SenseName.SIGHT, "kettle", salience=0.8),
            Percept(SenseName.HEARING, "voice:Tom", salience=0.9),
        ])
        line = Voice().say(Intent(ActionType.SPEAK), percepts, {}, mood="curious")
        self.assertIn("kettle", line)
        self.assertIn("Tom", line)
        self.assertIn("Go on, then.", line)

    def test_empty_room_is_admitted(self):
        line = Voice().say(Intent(ActionType.SPEAK), PerceptSet(), {})
        self.assertIn("quiet", line)

    def test_length_is_bounded(self):
        percepts = PerceptSet(percepts=[Percept(SenseName.SIGHT, f"thing{i}", salience=0.5) for i in range(20)])
        line = Voice(max_words=10).describe(percepts, {})
        self.assertLessEqual(len(line.split()), 11)


if __name__ == "__main__":
    unittest.main()
