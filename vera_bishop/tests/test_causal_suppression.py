"""One steering channel: a harmful contact may demote its own repeat.

The scaffold is otherwise advisory. These tests prove the exception behaves as
narrowly as it is described:

* a burn leaves causal evidence that demotes the *same action on the same
  subject* on the next tick, and the loop visibly does something else;
* with that evidence absent, the same loop does the harmful thing;
* the demotion expires on the tick clock, and another bad experience extends
  it — it is not a permanent veto;
* the action chosen after a demotion is the one she would have taken if the
  candidate had never been available, so suppression removes a candidate
  rather than inventing one;
* with no repeated candidate, the run is unchanged.

The world is deliberately minimal: one hot solid object, no voice, no food, no
rooms. That leaves the contact rule as the only interesting candidate.
"""
from __future__ import annotations

import shutil
import tempfile
import unittest
from types import SimpleNamespace

from vera_bishop import build
from vera_bishop.bark.contracts import ActionType
from vera_bishop.branches.cognition.causal import CausalModel, CausalStatus
from vera_bishop.branches.cognition.scaffold import ScaffoldCognition
from vera_bishop.sandbox.world import Thing, World, default_world


def hot_room() -> World:
    """One thing, and touching it hurts."""
    world = World(ambient_light=0.5, humidity=0.5, temperature=0.5)
    world.add_thing(Thing("hearth_stone", 1.1, 1.0, brightness=0.5, contrast=0.5,
                          saturation=0.3, solid=True, heat=0.9))
    return world


class TestCausalSuppression(unittest.TestCase):
    def setUp(self) -> None:
        self.homes: list[str] = []

    def tearDown(self) -> None:
        for home in self.homes:
            shutil.rmtree(home, ignore_errors=True)

    # -- helpers -------------------------------------------------------------
    def _loop(self, world: World | None = None):
        home = tempfile.mkdtemp(prefix="vera-suppress-")
        self.homes.append(home)
        return build(home, world=world if world is not None else hot_room())

    def _burn_once(self, vera):
        """Drive ticks until the contact rule fires and the world hurts her."""
        for _ in range(8):
            report = vera.tick()
            if report.intent.action is ActionType.TOUCH and report.result.harm > 0:
                return report
        self.fail("no harmful contact within eight ticks")

    @staticmethod
    def _offer_again(vera) -> None:
        """Remove what would keep the candidate from being offered at all.

        ``_touched`` is the one-contact habit, and the association warning is a
        separate channel with its own test. Clearing both in every branch
        leaves the causal demotion as the only difference under test.
        """
        vera.executive._touched.clear()
        vera.association.links.clear()

    @staticmethod
    def _stream(report) -> tuple:
        return (report.intent.action.value, report.intent.target,
                report.intent.reason, tuple(report.notes))

    # -- (a) the loop-level behaviour change --------------------------------
    def test_a_burn_demotes_the_same_touch_on_the_next_tick(self):
        suppressed = self._loop()
        burned = self._burn_once(suppressed)
        self.assertEqual(burned.intent.target, "hearth_stone")

        control = self._loop()
        self._burn_once(control)

        # The evidence exists before the controlled tick, and it is about the
        # exact pair, not about touching in general.
        self.assertTrue(suppressed.scaffold.suppressions(3, ["hearth_stone"]))
        self.assertEqual(suppressed.scaffold.suppressions(3, ["lamp"]), {})

        self._offer_again(suppressed)
        self._offer_again(control)
        # A first burn already drags this pair's reinforcement estimate to
        # 0.3875, below the executive's 0.4 contact gate: without holding the
        # estimate neutral in both branches the test would prove that
        # reinforcement works, not that this channel does. The shipped default
        # therefore usually refuses the repeat before the demotion is reached;
        # the signal is the deciding reason only while that estimate is neutral.
        self.assertLess(control.reinforcement.reliability["touch@hearth_stone"], 0.4)
        for vera in (suppressed, control):
            vera.reinforcement.reliability["touch@hearth_stone"] = 0.5
        control.scaffold.causal = CausalModel()  # the control never learned

        after = suppressed.tick()
        normal = control.tick()

        self.assertEqual(after.tick, normal.tick)
        self.assertEqual(normal.intent.action, ActionType.TOUCH)
        self.assertEqual(normal.intent.target, "hearth_stone")
        self.assertGreater(normal.result.harm, 0.0)

        self.assertNotEqual(after.intent.action, ActionType.TOUCH)
        demoted = after.mobius["scaffold"]["suppression"]["demoted"]
        self.assertEqual(len(demoted), 1)
        self.assertEqual(demoted[0]["signal"], "suppress")
        self.assertEqual(demoted[0]["subject"], "hearth_stone")
        self.assertIn("followed by harm", demoted[0]["reason"])
        self.assertEqual(after.mobius["scaffold"]["suppression"]["chosen"]["action"],
                         after.intent.action.value)
        self.assertEqual(after.result.harm, 0.0)

    # -- (b) expiry and renewal --------------------------------------------
    def test_the_signal_expires_on_the_tick_clock(self):
        engine = ScaffoldCognition()
        intent = SimpleNamespace(target="kettle", action=SimpleNamespace(value="touch"))
        engine.observe(10, ["kettle"], outcome="burn", harm=18.0, intent=intent)

        self.assertTrue(engine.suppressions(10, ["kettle"]))
        self.assertTrue(engine.suppressions(34, ["kettle"]))   # age 24, decayed but above the floor
        self.assertFalse(engine.suppressions(35, ["kettle"]))  # age 25, below the floor

        # A second bad experience restarts the window — and lengthens it,
        # because the link itself is stronger.
        engine.observe(40, ["kettle"], outcome="burn", harm=18.0, intent=intent)
        self.assertTrue(engine.suppressions(74, ["kettle"]))   # age 34
        self.assertFalse(engine.suppressions(75, ["kettle"]))  # age 35

    def test_contrary_evidence_withdraws_the_signal(self):
        engine = ScaffoldCognition()
        engine.causal.observe("touch:kettle", "harm", polarity="opposes",
                              confidence=0.9, timestamp=5.0)
        buried = engine.causal.get("touch:kettle", "harm")
        self.assertEqual(buried.status, CausalStatus.REFUTED)
        self.assertEqual(engine.suppressions(6, ["kettle"]), {})

    # -- (c) candidate containment -----------------------------------------
    def test_suppression_only_demotes_to_an_action_she_could_already_take(self):
        suppressed = self._loop()
        self._burn_once(suppressed)
        self._offer_again(suppressed)

        # The candidate she would take if contact had never been available:
        # the habit still blocks it, and there is no causal evidence.
        unavailable = self._loop()
        self._burn_once(unavailable)
        unavailable.association.links.clear()
        unavailable.scaffold.causal = CausalModel()
        # `_touched` still contains the stone, so the ladder cannot offer it.

        after = suppressed.tick()
        instead = unavailable.tick()

        self.assertNotEqual(after.intent.action, ActionType.TOUCH)
        self.assertEqual(
            (after.intent.action, after.intent.target, after.intent.reason),
            (instead.intent.action, instead.intent.target, instead.intent.reason),
            "the demoted branch invented a choice instead of taking the one "
            "that was already reachable",
        )

    # -- (d) no evidence, no change ----------------------------------------
    def test_without_a_repeated_candidate_the_run_is_unchanged(self):
        normal = self._loop(default_world())
        control = self._loop(default_world())
        normal_stream, control_stream = [], []
        demotions = 0
        for _ in range(25):
            # The control cannot hold causal evidence, so no demotion can fire.
            control.scaffold.causal = CausalModel()
            first = normal.tick()
            second = control.tick()
            normal_stream.append(self._stream(first))
            control_stream.append(self._stream(second))
            frame = first.mobius["scaffold"]["suppression"]
            if frame:
                demotions += len(frame.get("demoted", []))

        self.assertEqual(normal_stream, control_stream)
        self.assertEqual(demotions, 0,
                         "the channel fired where no burnt candidate was offered again")
        self.assertTrue(any(r.intent.action is ActionType.TOUCH for r in normal.reports),
                        "the fixture never produced a contact, so this proves nothing")


if __name__ == "__main__":
    unittest.main()
