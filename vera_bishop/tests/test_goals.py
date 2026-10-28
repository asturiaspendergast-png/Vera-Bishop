"""Standing goals: what she is in the middle of doing.

A goal is only worth having if it changes the decision and then gets out of the
way. These tests hold it to that:

* at most three are open, and a fourth is refused rather than queued;
* the same goal on the same tick is one intention, and replaying it cannot
  resurrect one that is already finished;
* preconditions decide when it is due — visible for ``look``, visible and out
  of reach for ``move``, and never below the energy floor;
* it is completed by the action it asks for, completed on arrival, or
  abandoned on the tick clock when the window closes;
* only ``look`` and ``move`` can be intentions, so a goal can never bypass the
  reinforcement gate or a causal demotion;
* a goal survives a restart with its deadline and progress, and still steers
  the next tick;
* with derivation off and no goals the run is unchanged — the reactive
  baseline a host can still ask for, now that a default run derives intentions
  from consolidated memory (see ``test_goal_derivation.py``).

The world is deliberately minimal: one visible object, out of reach, with no
voice, food or rooms. That leaves the ladder's own "walk toward it" rule as the
only thing a goal can displace, so the difference on the tick is unambiguous.
"""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from vera_bishop import build
from vera_bishop.bark.contracts import ActionType
from vera_bishop.branches.action.goals import (
    ABANDONED,
    DONE,
    OPEN,
    SAVE_NAME,
    GoalLedger,
    StandingGoal,
)
from vera_bishop.sandbox.world import Thing, World, default_world


def coin_room() -> World:
    """One object at (4.0, 1.5); she starts at (1.0, 1.0), well out of reach."""
    world = World(ambient_light=0.5, humidity=0.5, temperature=0.5)
    world.add_thing(Thing("coin", 4.0, 1.5, brightness=0.6, contrast=0.7,
                          saturation=0.4))
    return world


class GoalTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.homes: list[str] = []

    def tearDown(self) -> None:
        for home in self.homes:
            shutil.rmtree(home, ignore_errors=True)

    def _home(self) -> str:
        home = tempfile.mkdtemp(prefix="vera-goals-")
        self.homes.append(home)
        return home

    def _loop(self, world: World | None = None):
        return build(self._home(), world=world if world is not None else coin_room())

    @staticmethod
    def _visible(distance: float = 3.0) -> dict[str, tuple[float, float]]:
        return {"coin": (1.0 + distance, 1.0)}

    @staticmethod
    def _stream(report) -> tuple:
        return (report.intent.action.value, report.intent.target, report.intent.reason)


class TestLedgerRules(GoalTestCase):
    def test_at_most_three_intentions_are_open(self):
        ledger = GoalLedger()
        for name in ("coin", "lamp", "kettle"):
            self.assertIsNotNone(ledger.add(f"watch the {name}", source="host",
                                            action="look", target=name, tick=0))
        self.assertIsNone(
            ledger.add("watch the door", source="host", action="look", target="door", tick=0),
            "a fourth intention was accepted")
        self.assertEqual(len(ledger.open_goals()), 3)

        # Finishing one makes room; the ledger is a limit, not a life sentence.
        ledger.complete(ledger.open_goals()[0].goal_id, tick=1)
        self.assertIsNotNone(
            ledger.add("watch the door", source="host", action="look", target="door", tick=1))

    def test_the_same_goal_on_the_same_tick_is_one_intention(self):
        ledger = GoalLedger()
        first = ledger.add("watch the coin", source="host", action="look",
                           target="coin", tick=4)
        second = ledger.add("watch the coin", source="host", action="look",
                            target="coin", tick=4)
        self.assertIs(first, second)
        self.assertEqual(len(ledger.goals), 1)
        self.assertEqual(first.goal_id, "look:coin:4")

    def test_a_finished_goal_is_not_resurrected_by_a_replay(self):
        ledger = GoalLedger()
        goal = ledger.add("watch the coin", source="host", action="look",
                          target="coin", tick=4)
        ledger.complete(goal.goal_id, tick=4)
        replay = ledger.add("watch the coin", source="host", action="look",
                            target="coin", tick=4)
        self.assertEqual(replay.status, DONE)
        self.assertEqual(ledger.open_goals(), [])

    def test_only_safe_actions_can_be_intentions(self):
        ledger = GoalLedger()
        for action in ("touch", "consume", "speak"):
            with self.assertRaises(ValueError):
                ledger.add(f"try to {action}", source="host", action=action,
                           target="kettle", tick=0)
        self.assertEqual(ledger.goals, [])
        # And the same guard holds when a stored file is read.
        with self.assertRaises(ValueError):
            StandingGoal.from_dict({
                "goal_id": "touch:kettle:0", "statement": "touch it",
                "source": "host", "action": "touch", "target": "kettle",
                "created_tick": 0, "deadline_tick": 10,
            })

    def test_preconditions_decide_when_a_goal_is_due(self):
        ledger = GoalLedger()
        look = ledger.add("watch the coin", source="host", action="look",
                          target="coin", tick=0)
        move = ledger.add("go to the coin", source="host", action="move",
                          target="coin", tick=0)
        position = (1.0, 1.0)

        self.assertIs(ledger.due(1, energy=0.8, visible=self._visible(), position=position), look)
        self.assertIsNone(ledger.due(1, energy=0.8, visible={}, position=position))
        self.assertIsNone(ledger.due(1, energy=0.2, visible=self._visible(), position=position),
                          "a goal spent energy she does not have")

        ledger.complete(look.goal_id, tick=1)
        self.assertIs(ledger.due(2, energy=0.8, visible=self._visible(), position=position), move)
        self.assertIsNone(
            ledger.due(2, energy=0.8, visible={"coin": (1.2, 1.0)}, position=position),
            "already beside the coin, so walking to it would be a loop")

    def test_a_look_goal_completes_when_it_is_pursued(self):
        ledger = GoalLedger()
        goal = ledger.add("watch the coin", source="host", action="look",
                          target="coin", tick=0)
        ledger.advance(1, position=(1.0, 1.0), visible=self._visible(), pursued=goal.goal_id)
        self.assertEqual(goal.status, DONE)
        self.assertEqual(goal.progress, 1)

    def test_a_move_goal_completes_on_arrival(self):
        ledger = GoalLedger()
        goal = ledger.add("go to the coin", source="host", action="move",
                          target="coin", tick=0)
        ledger.advance(1, position=(1.0, 1.0), visible=self._visible(), pursued=goal.goal_id)
        self.assertEqual(goal.status, OPEN)
        self.assertEqual(goal.progress, 1)
        ledger.advance(2, position=(3.6, 1.0), visible=self._visible(distance=2.6),
                       pursued=goal.goal_id)
        self.assertEqual(goal.status, DONE, "arrival did not close the intention")

    def test_an_unreachable_goal_is_abandoned_when_its_window_closes(self):
        ledger = GoalLedger()
        goal = ledger.add("watch the ghost", source="host", action="look",
                          target="ghost", tick=0, ttl=5)
        for tick in range(1, 6):
            ledger.advance(tick, position=(1.0, 1.0), visible={})
        self.assertEqual(goal.status, OPEN, "abandoned before its window closed")
        report = ledger.advance(6, position=(1.0, 1.0), visible={})
        self.assertEqual(goal.status, ABANDONED)
        self.assertIn(goal.goal_id, report["abandoned"])
        self.assertIsNone(ledger.due(6, energy=0.8, visible={}, position=(1.0, 1.0)))

    def test_the_ledger_is_deterministic(self):
        def run() -> dict:
            ledger = GoalLedger()
            ledger.add("watch the coin", source="host", action="look", target="coin", tick=0)
            ledger.add("go to the coin", source="host", action="move", target="coin", tick=0)
            for tick in (1, 2, 3):
                ledger.advance(tick, position=(1.0 + tick, 1.0),
                               visible=self._visible(distance=3.0 - tick), pursued=None)
            return ledger.to_dict()

        self.assertEqual(run(), run())


class TestGoalsPersist(GoalTestCase):
    def test_a_goal_survives_a_restart_with_its_deadline(self):
        home = self._home()
        ledger = GoalLedger.open(home)
        goal = ledger.add("go to the coin", source="host", action="move",
                          target="coin", tick=2, ttl=40)
        ledger.advance(3, position=(1.5, 1.0), visible=self._visible(), pursued=goal.goal_id)
        ledger.save()

        restored = GoalLedger.open(home)
        self.assertEqual([g.goal_id for g in restored.goals], [goal.goal_id])
        back = restored.get(goal.goal_id)
        self.assertEqual((back.status, back.deadline_tick, back.progress),
                         (OPEN, goal.deadline_tick, 1))
        self.assertEqual(restored.snapshot()["store"], str(Path(home) / SAVE_NAME))

    def test_saving_what_was_loaded_is_byte_identical(self):
        home = self._home()
        ledger = GoalLedger.open(home)
        ledger.add("watch the coin", source="host", action="look", target="coin", tick=0)
        first = ledger.save().read_bytes()
        second = GoalLedger.open(home).save().read_bytes()
        self.assertEqual(first, second)
        self.assertFalse((Path(home) / (SAVE_NAME + ".tmp")).exists())

    def test_an_unsupported_version_is_refused(self):
        home = self._home()
        (Path(home) / SAVE_NAME).write_text(json.dumps({"version": 99, "goals": []}),
                                            encoding="utf-8")
        with self.assertRaises(ValueError):
            GoalLedger.open(home)


class TestGoalsSteerTheLoop(GoalTestCase):
    def test_a_goal_changes_the_next_tick_and_then_closes(self):
        watched = self._loop()
        control = self._loop()
        watched.tick()
        control.tick()  # tick 1: both look at the novelty

        goal = watched.goals.add("watch the coin", source="host", action="look",
                                 target="coin", tick=watched.tick_count)
        self.assertIsNotNone(goal)

        after = watched.tick()
        normal = control.tick()

        self.assertEqual(after.intent.action, ActionType.LOOK)
        self.assertEqual(after.intent.target, "coin")
        self.assertEqual(after.intent.parameters.get("goal"), goal.goal_id)
        self.assertTrue(after.intent.reason.startswith("goal: watch the coin"))
        self.assertEqual(normal.intent.action, ActionType.MOVE,
                         "the control was already going to look, so this proves nothing")
        self.assertIsNone(normal.intent.parameters.get("goal"))
        self.assertEqual(goal.status, DONE)
        self.assertEqual(after.mobius["goals"]["last"]["pursued"], goal.goal_id)
        self.assertEqual(watched.state()["goals"]["counts"][DONE], 1)

    def test_a_goal_still_steers_after_a_restart(self):
        home = self._home()
        first = build(home, world=coin_room())
        goal = first.goals.add("go to the coin", source="host", action="move",
                               target="coin", tick=first.tick_count, ttl=40)
        opening = first.tick()
        self.assertEqual(opening.intent.parameters.get("goal"), goal.goal_id)
        self.assertEqual(goal.status, OPEN)

        second = build(home, world=coin_room())
        restored = second.goals.get(goal.goal_id)
        self.assertIsNotNone(restored, "the intention did not survive the restart")
        self.assertEqual(restored.status, OPEN)
        self.assertEqual(restored.deadline_tick, goal.deadline_tick)

        again = second.tick()
        self.assertEqual(again.intent.parameters.get("goal"), goal.goal_id)
        self.assertEqual(again.intent.action, ActionType.MOVE)

        for _ in range(6):
            second.tick()
            if restored.status == DONE:
                break
        self.assertEqual(restored.status, DONE, "she never arrived at her own goal")
        # The tick that arrived was still the goal's; the next one is hers again.
        after = second.tick()
        self.assertIsNone(after.intent.parameters.get("goal"))

    def test_an_unreachable_goal_is_abandoned_not_pursued_forever(self):
        vera = self._loop()
        goal = vera.goals.add("watch the ghost", source="host", action="look",
                              target="ghost", tick=vera.tick_count, ttl=2)
        for _ in range(4):
            vera.tick()
        self.assertEqual(goal.status, ABANDONED)
        self.assertEqual(vera.state()["goals"]["open"], [])

    def test_without_goals_the_run_is_unchanged(self):
        # Derivation is on by default now; this pins the old reactive baseline
        # for a host that turns it off, so the prior measurements still hold.
        first = build(self._home(), world=default_world(), derive_goals=False)
        second = build(self._home(), world=default_world(), derive_goals=False)
        stream_a, stream_b = [], []
        for _ in range(15):
            stream_a.append(self._stream(first.tick()))
            stream_b.append(self._stream(second.tick()))
        self.assertEqual(stream_a, stream_b)
        self.assertEqual(first.state()["goals"]["counts"][OPEN], 0)

    def test_a_goal_cannot_ask_for_contact_or_food(self):
        vera = self._loop()
        for action in ("touch", "consume"):
            with self.assertRaises(ValueError):
                vera.goals.add(f"try to {action}", source="host", action=action,
                               target="coin", tick=vera.tick_count)
        self.assertEqual(vera.state()["goals"]["open"], [])


if __name__ == "__main__":
    unittest.main()
