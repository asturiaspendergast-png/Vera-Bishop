"""Recollection: recalled records become cues, and cues change a decision.

The distinction these tests protect is the one that was missing before: the
loop used to recall records and keep only their number. Here a record without
structured tags produces no cue at all, so nothing is inferred from prose.
"""
from __future__ import annotations

import shutil
import tempfile
import unittest

from vera_bishop.bark.contracts import ActionType, BodyState, Percept, PerceptSet, SenseName
from vera_bishop.branches.action.executive import Executive
from vera_bishop.branches.memory.recollection import MemoryCue, Recollection
from vera_bishop.sandbox.world import Thing, World
from vera_bishop.trunk.loop import VeraLoop
from vera_bishop.branches.memory.codex_bridge import CodexBridge


def record(subject: str, point: tuple[float, float], *, memory_id: str = "m1",
           created_at: str = "2026-10-26T00:00:00.000Z", tags: list[str] | None = None) -> dict:
    """A recalled record shaped the way the codex returns one."""
    base = ["sight", "percept", f"label:{subject}", f"at:{point[0]},{point[1]}"]
    return {
        "memory_id": memory_id,
        "tags": tags if tags is not None else base,
        "created_at": created_at,
        "content": f"[sight] {subject} | salience=0.500",
    }


def percepts_of(*items: Percept) -> PerceptSet:
    return PerceptSet(percepts=list(items), tick=1)


def sight(label: str, x: float, y: float, *, salience: float = 0.5, novelty: float = 0.1) -> Percept:
    return Percept(sense=SenseName.SIGHT, label=label, salience=salience, novelty=novelty,
                   confidence=0.7, spatial=(x, y))


AFFECT = {"energy": 0.9, "caution": 0.3, "curiosity": 0.6, "sociability": 0.4}


class TestCueParsing(unittest.TestCase):
    def test_tagged_record_becomes_a_cue(self):
        recollection = Recollection.from_hits([record("bread", (0.9, 1.4))])
        cue = recollection.get("bread")
        self.assertIsNotNone(cue)
        self.assertEqual(cue.point, (0.9, 1.4))
        self.assertEqual(cue.sightings, 1)

    def test_untagged_records_are_skipped_not_guessed(self):
        untagged = {"memory_id": "a", "tags": ["action", "look"], "created_at": "",
                    "content": "action look on 'bread': looking at bread"}
        recollection = Recollection.from_hits([untagged])
        self.assertEqual(len(recollection), 0)
        self.assertEqual(recollection.skipped, 1)

    def test_a_malformed_point_is_no_point(self):
        broken = record("bread", (0.0, 0.0), tags=["sight", "label:bread", "at:left_of_here"])
        self.assertEqual(len(Recollection.from_hits([broken])), 0)

    def test_sightings_accumulate_and_the_newest_point_wins(self):
        old = record("cat", (3.0, 2.0), memory_id="old", created_at="2026-10-26T00:00:00.000Z")
        new = record("cat", (4.5, 2.5), memory_id="new", created_at="2026-10-26T00:00:05.000Z")
        cue = Recollection.from_hits([old, new]).get("cat")
        self.assertEqual(cue.sightings, 2)
        self.assertEqual(cue.point, (4.5, 2.5))
        self.assertEqual(cue.memory_ids, ("old", "new"))

    def test_visible_things_are_not_unseen_cues(self):
        recollection = Recollection.from_hits([record("cat", (3.0, 2.0)), record("kettle", (1.2, 0.2))])
        self.assertEqual([cue.subject for cue in recollection.unseen({"cat"})], ["kettle"])

    def test_confidence_stays_below_certainty(self):
        many = [record("cat", (3.0, 2.0), memory_id=f"m{i}") for i in range(50)]
        cue = Recollection.from_hits(many).get("cat")
        self.assertEqual(cue.sightings, 50)
        self.assertLessEqual(cue.confidence, 0.8)


class TestExecutiveUsesCues(unittest.TestCase):
    def test_memory_moves_her_to_a_place_she_observed(self):
        executive = Executive(rooms={"hearth": (0.0, 0.0)})
        cue = MemoryCue(subject="bread", point=(0.9, 1.4), sightings=3,
                        last_seen="2026-10-26T00:00:00.000Z")
        intent = executive.decide(
            tick=1,
            percepts=percepts_of(sight("lamp", 0.5, 0.4)),
            attention=[sight("lamp", 0.5, 0.4)],
            affect=dict(AFFECT),
            body_position=(5.0, 5.0),
            cues=[cue],
        )
        self.assertEqual(intent.action, ActionType.MOVE)
        self.assertEqual(intent.target, "bread")
        self.assertTrue(intent.reason.startswith("memory:"), intent.reason)
        self.assertEqual((intent.parameters["x"], intent.parameters["y"]), (0.9, 1.4))

    def test_a_thing_in_sight_is_not_a_memory_target(self):
        executive = Executive(rooms={"hearth": (0.0, 0.0)})
        cue = MemoryCue(subject="bread", point=(0.9, 1.4))
        intent = executive.decide(
            tick=1,
            percepts=percepts_of(sight("bread", 0.9, 1.4)),
            attention=[sight("bread", 0.9, 1.4)],
            affect=dict(AFFECT),
            body_position=(5.0, 5.0),
            cues=[cue],
        )
        self.assertFalse(intent.reason.startswith("memory:"), intent.reason)

    def test_without_cues_the_old_wander_rule_still_runs(self):
        executive = Executive(rooms={"hearth": (0.0, 0.0), "garden": (6.0, 1.0)})
        intent = executive.decide(
            tick=1,
            percepts=percepts_of(),
            attention=[],
            affect=dict(AFFECT),
            body_position=(5.0, 5.0),
        )
        self.assertFalse(intent.reason.startswith("memory:"), intent.reason)

    def test_one_return_trip_per_subject(self):
        executive = Executive(rooms={})
        cue = MemoryCue(subject="bread", point=(0.9, 1.4))
        first = executive.decide(tick=1, percepts=percepts_of(), attention=[], affect=dict(AFFECT),
                                 body_position=(5.0, 5.0), cues=[cue])
        self.assertEqual(first.target, "bread")
        # She walked there; standing in it must consume the cue, not re-trigger it.
        executive.decide(tick=2, percepts=percepts_of(), attention=[], affect=dict(AFFECT),
                         body_position=(0.95, 1.4), cues=[cue])
        third = executive.decide(tick=3, percepts=percepts_of(), attention=[], affect=dict(AFFECT),
                                 body_position=(5.0, 5.0), cues=[cue])
        self.assertFalse(third.reason.startswith("memory:"), third.reason)


class TestLoopRecollection(unittest.TestCase):
    """The loop asks memory about what just left the room, not about what is here."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="vera-recall-")
        self.world = World(ambient_light=0.6)
        self.world.map.add("hearth", 0.0, 0.0)
        self.world.add_thing(Thing("ribbon", 2.0, 2.0, brightness=0.7, contrast=0.6))
        self.body = BodyState(x=0.0, y=0.0, energy=0.9)
        self.world.bind(self.body)
        self.vera = VeraLoop(self.world, CodexBridge(self.home), body=self.body)

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_a_thing_that_leaves_is_looked_for_where_it_was(self):
        first = self.vera.tick()
        self.assertIn("ribbon", first.percepts.labels())

        self.world.things.clear()          # it is gone from the room
        second = self.vera.tick()

        self.assertEqual(second.intent.action, ActionType.MOVE)
        self.assertEqual(second.intent.target, "ribbon")
        self.assertTrue(second.intent.reason.startswith("memory:"), second.intent.reason)
        self.assertEqual(second.mobius["memory"]["query"], "ribbon")
        self.assertEqual(second.mobius["memory"]["used"], "ribbon")
        self.assertGreaterEqual(second.mobius["memory"]["hits"], 1)

    def test_the_cue_survives_a_restart(self):
        self.vera.tick()
        second = VeraLoop(self.world, CodexBridge(self.home), body=self.body)
        recollection = Recollection.from_hits(second.memory.recall("ribbon", limit=5, kind="spatial"))
        cue = recollection.get("ribbon")
        self.assertIsNotNone(cue)
        self.assertEqual(cue.point, (2.0, 2.0))


if __name__ == "__main__":
    unittest.main()
