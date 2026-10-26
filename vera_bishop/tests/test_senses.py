"""The Big Five: same pipeline, five modalities, one fusion step."""
from __future__ import annotations

import unittest

from vera_bishop.bark.contracts import Phase, SenseName
from vera_bishop.branches.perception.big_five import BigFive
from vera_bishop.branches.perception.hearing import HearingOrgan
from vera_bishop.branches.perception.scent import ScentOrgan
from vera_bishop.branches.perception.sight import SightOrgan
from vera_bishop.branches.perception.taste import TasteOrgan
from vera_bishop.branches.perception.touch import TouchOrgan
from vera_bishop.sandbox.world import (
    Noise, Substance, Thing, World, default_world,
)

EXPECTED = [Phase.TRANSDUCE.value, Phase.NORMALIZE.value, Phase.ATTEND.value, Phase.ENCODE.value]


class FixedPort:
    def __init__(self, sense, data):
        self.sense = sense
        self.data = data

    def sample(self):
        return self.data


class FailingPort:
    def __init__(self, sense):
        self.sense = sense

    def sample(self):
        raise RuntimeError("sensor unplugged")


class TestPipeline(unittest.TestCase):
    def test_every_organ_runs_the_phases_in_order(self):
        world = default_world()
        big = BigFive(world)
        percepts = big.perceive(1)
        self.assertTrue(percepts.percepts)
        order = {phase.value: index for index, phase in enumerate(Phase)}
        for percept in percepts.percepts:
            trace = list(percept.phase_trace)
            self.assertEqual(trace[0], Phase.TRANSDUCE.value, msg=f"{percept.sense} did not transduce first")
            self.assertEqual(trace[-1], Phase.ENCODE.value, msg=f"{percept.sense} did not encode last")
            indices = [order[name] for name in trace]
            self.assertEqual(indices, sorted(indices), msg=f"{percept.sense} broke phase order: {trace}")
            self.assertLessEqual(len(trace), 6)
        self.assertEqual(set(big.last_traces), {s.value for s in SenseName})

    def test_touch_repeats_normalize(self):
        port = FixedPort(SenseName.TOUCH, {"contacts": [{"label": "wall", "pressure": 0.8}], "temperature": 0.4})
        percepts = TouchOrgan(port).perceive(seen=set())
        self.assertTrue(percepts)
        trace = list(percepts[0].phase_trace)
        self.assertEqual(trace.count(Phase.NORMALIZE.value), 2, msg=str(trace))
        self.assertEqual(trace[0], Phase.TRANSDUCE.value)
        self.assertEqual(trace[-1], Phase.ENCODE.value)

    def test_taste_is_silent_without_a_substance(self):
        port = FixedPort(SenseName.TASTE, {"substances": []})
        self.assertEqual(TasteOrgan(port).perceive(seen=set()), [])

    def test_taste_classifies_by_dominant_axis(self):
        port = FixedPort(SenseName.TASTE, {"substances": [{"label": "honey", "sweet": 0.9, "bitter": 0.1}]})
        percepts = TasteOrgan(port).perceive(seen=set())
        self.assertTrue(percepts[0].label.startswith("sweet:"))

    def test_sight_carries_spatial_coordinates(self):
        world = World()
        world.add_thing(Thing("cup", 2.0, 3.0, brightness=0.9, contrast=0.9, saturation=0.5))
        percepts = SightOrgan(FixedPort(SenseName.SIGHT, world.sample(SenseName.SIGHT))).perceive(seen=set())
        self.assertEqual(percepts[0].spatial, (2.0, 3.0))

    def test_hearing_marks_a_voice_and_names_the_speaker(self):
        port = FixedPort(SenseName.HEARING, {"sounds": [
            {"label": "bang", "loudness": 0.6}, {"label": "speech", "loudness": 0.5, "voice": True, "speaker": "Tom"},
        ]})
        labels = [p.label for p in HearingOrgan(port).perceive(seen=set())]
        self.assertIn("voice:Tom", labels)

    def test_scent_tracks_fading(self):
        port = FixedPort(SenseName.SCENT, {"scents": {"rain": 0.9}})
        organ = ScentOrgan(port)
        organ.perceive(seen=set())
        port.data = {"scents": {"rain": 0.1}}
        percept = organ.perceive(seen=set())[0]
        self.assertLess(percept.features["trend"], 0.5)


class TestFusion(unittest.TestCase):
    def test_caps_are_enforced(self):
        world = World()
        for i in range(40):
            world.add_thing(Thing(f"obj{i}", i * 0.1, 0.0, brightness=0.9, contrast=0.9))
        percepts = BigFive(world).perceive(1)
        sight = percepts.by_sense(SenseName.SIGHT)
        self.assertLessEqual(len(sight), 5)

    def test_one_broken_sense_does_not_blind_the_others(self):
        class HalfBroken(World):
            def sense_source(self, sense):
                if sense is SenseName.HEARING:
                    return FailingPort(sense)
                return super().sense_source(sense)

        world = HalfBroken()
        world.add_thing(Thing("lamp", 1.0, 1.0, brightness=0.9, contrast=0.9))
        percepts = BigFive(world).perceive(1)
        self.assertIn("hearing", percepts.skipped)
        self.assertTrue(percepts.by_sense(SenseName.SIGHT))

    def test_novelty_drops_on_second_sighting(self):
        world = World()
        world.add_thing(Thing("cup", 1.0, 1.0, brightness=0.9, contrast=0.9))
        big = BigFive(world)
        first = big.perceive(1).by_sense(SenseName.SIGHT)[0]
        second = big.perceive(2).by_sense(SenseName.SIGHT)[0]
        self.assertGreater(first.novelty, second.novelty)

    def test_salience_is_bounded(self):
        world = default_world()
        for percept in BigFive(world).perceive(1).percepts:
            self.assertGreaterEqual(percept.salience, 0.0)
            self.assertLessEqual(percept.salience, 1.0)
            self.assertLess(percept.confidence, 1.0, msg="confidence must never reach 1.0")


if __name__ == "__main__":
    unittest.main()
