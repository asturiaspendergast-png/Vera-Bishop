"""The thought lattice: deterministic, bounded, and actually in the tick."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from vera_bishop.bark.contracts import Percept, SenseName
from vera_bishop.branches.cognition.attention import Attention
from vera_bishop.branches.cognition.lattice import MAX_SIZE, MAX_WEIGHT, ThoughtLattice
from vera_bishop.branches.memory.codex_bridge import CodexBridge
from vera_bishop.sandbox.world import default_world
from vera_bishop.trunk.loop import VeraLoop


class TestLatticeMechanics(unittest.TestCase):
    def test_placement_is_a_hash_not_a_draw(self):
        first, second = ThoughtLattice(size=8), ThoughtLattice(size=8)
        self.assertEqual(first.slot_for("cat"), second.slot_for("cat"))
        self.assertNotEqual(first.slot_for("cat"), first.slot_for("kettle"))

    def test_same_seed_same_field(self):
        a, b = ThoughtLattice(size=8), ThoughtLattice(size=8)
        for lattice in (a, b):
            lattice.seed_many([("cat", 0.8), ("lamp", 0.5), ("kettle", 0.3)])
            lattice.tick()
        self.assertEqual(a.totals(), b.totals())

    def test_decay_reduces_activation(self):
        lattice = ThoughtLattice(size=8)
        lattice.seed("cat", 1.0)
        before = lattice.activation("cat")
        lattice.tick()
        after = lattice.activation("cat")
        self.assertLess(after, before, "one tick must not increase total activation")

    def test_diffusion_reaches_neighbours(self):
        lattice = ThoughtLattice(size=8)
        x, y = lattice.seed("cat", 1.0)
        lattice.tick()
        self.assertEqual(lattice.grid[y][x].concept, "cat")
        self.assertIn("cat", lattice.totals())

    def test_it_eventually_goes_quiet(self):
        lattice = ThoughtLattice(size=6)
        lattice.seed("cat", 1.0)
        for _ in range(200):
            lattice.tick()
        self.assertIsNone(lattice.dominant()[0])

    def test_weight_is_capped(self):
        lattice = ThoughtLattice(size=8)
        for _ in range(50):
            lattice.seed("cat", 1.0)
        self.assertLessEqual(lattice.grid[lattice.slot_for("cat")[1]][lattice.slot_for("cat")[0]].weight,
                             MAX_WEIGHT)
        self.assertLessEqual(max(lattice.totals().values()), MAX_WEIGHT * 9)

    def test_size_is_bounded(self):
        with self.assertRaises(ValueError):
            ThoughtLattice(size=MAX_SIZE + 1)
        with self.assertRaises(ValueError):
            ThoughtLattice(size=1)

    def test_active_is_ranked_and_bounded(self):
        lattice = ThoughtLattice(size=8)
        for name, weight in (("cat", 0.9), ("lamp", 0.4), ("kettle", 0.2)):
            lattice.seed(name, weight)
        ranked = lattice.active(2)
        self.assertEqual(len(ranked), 2)
        self.assertEqual(ranked[0][0], "cat")
        self.assertGreaterEqual(ranked[0][1], ranked[1][1])

    def test_round_trip(self):
        lattice = ThoughtLattice(size=6)
        lattice.seed_many([("cat", 0.8), ("lamp", 0.3)])
        lattice.tick()
        restored = ThoughtLattice.from_dict(lattice.to_dict())
        self.assertEqual(restored.totals(), lattice.totals())
        self.assertEqual(restored.tick_count, lattice.tick_count)

    def test_no_random_and_no_threads(self):
        source = Path(__import__("vera_bishop.branches.cognition.lattice", fromlist=["x"]).__file__).read_text(
            encoding="utf-8")
        for forbidden in ("import random", "import threading", "import socket", "time.sleep"):
            self.assertNotIn(forbidden, source)


class TestLatticeInTheTick(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.vera = VeraLoop(default_world(), CodexBridge(self.home.name))

    def test_report_carries_the_residual_field(self):
        report = self.vera.tick()
        lattice = report.mobius["lattice"]
        self.assertIn("dominant", lattice)
        self.assertIn("active", lattice)
        self.assertEqual(self.vera.lattice.tick_count, 1)

    def test_the_field_tracks_what_she_saw(self):
        seen = set()
        for _ in range(3):
            report = self.vera.tick()
            seen.update(report.attention)
            self.assertIsNotNone(report.mobius["lattice"]["dominant"])
        self.assertTrue(seen, "attention must have selected something to seed")

    def test_residual_is_held_in_working_memory(self):
        self.vera.tick()
        self.assertIn("residual_thought", self.vera.working.keys())

    def test_state_exposes_it(self):
        self.vera.run(2)
        state = self.vera.state()
        self.assertEqual(state["lattice"]["tick"], 2)
        self.assertIn("active", state["lattice"])


class TestAttentionReadsTheField(unittest.TestCase):
    """Unit-level: the multiplier is bounded, and it is what moves a percept."""

    def test_gain_scales_with_activation_and_is_hard_capped(self):
        attention = Attention()
        self.assertEqual(attention.residual_gains({}), {})
        # A faint field is ignored outright, not given a token nudge.
        self.assertEqual(attention.residual_gains({"cat": 0.2}), {})
        self.assertAlmostEqual(attention.residual_gains({"cat": 0.5})["cat"], 1.25)
        # Relative: the strongest concept gets the allowance, the rest less.
        ranked = attention.residual_gains({"cat": 2.0, "lamp": 1.0})
        self.assertAlmostEqual(ranked["cat"], 1.25)
        self.assertAlmostEqual(ranked["lamp"], 1.125)
        # Asking for an enormous weight does not buy an enormous gain.
        self.assertAlmostEqual(attention.residual_gains({"cat": 1e6, "lamp": 1.0})["cat"], 1.25)
        # The ceiling cannot be raised past 50% by construction.
        self.assertLessEqual(Attention(residual_gain=99.0).residual_gain, 0.5)

    def test_a_tie_is_broken_by_the_field(self):
        attention = Attention(capacity=1)
        cat = Percept(SenseName.SIGHT, "cat", salience=0.30)
        lamp = Percept(SenseName.SIGHT, "lamp", salience=0.34)
        self.assertEqual(attention.select([cat, lamp])[0].label, "lamp")
        chosen = attention.select([cat, lamp], residual={"cat": 5.0})
        self.assertEqual(chosen[0].label, "cat")
        self.assertEqual(attention.last_residual_gains, {"cat": 1.25})

    def test_a_strong_new_percept_still_wins(self):
        attention = Attention(capacity=1)
        held = Percept(SenseName.SIGHT, "lamp", salience=0.30)
        loud = Percept(SenseName.SIGHT, "fire", salience=0.95)
        chosen = attention.select([held, loud], residual={"lamp": 10.0})
        self.assertEqual(chosen[0].label, "fire", "the lattice must not veto the room")


class TestLatticeSteersTheNextTick(unittest.TestCase):
    """Loop-level: the field is read before it is seeded, and it shows in the report."""

    def _loop(self) -> VeraLoop:
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        return VeraLoop(default_world(), CodexBridge(home.name))

    def test_held_concept_shifts_the_next_tick_attention(self):
        control = self._loop()
        seeded = self._loop()
        seeded.lattice.seed("kettle", 10.0)

        cold = control.tick()
        warm = seeded.tick()

        self.assertNotIn("kettle", cold.attention, "baseline must not already attend the kettle")
        self.assertIn("kettle", warm.attention, "a held concept must be able to enter attention")
        bias = warm.mobius["lattice"]["bias"]
        self.assertEqual(bias["read_tick"], 0)
        self.assertEqual(bias["applied"]["kettle"], 1.25)
        self.assertIn("kettle", bias["offered"])
        # Observable from state as well, not only from the report.
        self.assertEqual(seeded.state()["lattice"]["bias"].get("kettle"), 1.25)

    def test_a_strong_competing_percept_still_wins_in_the_loop(self):
        seeded = self._loop()
        seeded.lattice.seed("kettle", 10.0)
        report = seeded.tick()
        self.assertEqual(report.attention[0], "cat", "the salient cat must still lead")
        self.assertLess(report.attention.index("cat"), report.attention.index("kettle"))

    def test_replay_is_identical_with_bias(self):
        def transcript() -> list[tuple]:
            vera = self._loop()
            vera.lattice.seed("kettle", 10.0)
            out = []
            for _ in range(4):
                report = vera.tick()
                out.append((
                    tuple(report.attention),
                    report.intent.action.value,
                    report.intent.target,
                    tuple(report.mobius["lattice"]["active"]),
                    tuple(sorted(report.mobius["lattice"]["bias"]["applied"].items())),
                ))
            return out

        self.assertEqual(transcript(), transcript())

    def test_unreinforced_concept_fades_and_stops_biasing(self):
        vera = self._loop()
        vera.lattice.seed("ghost", 10.0)
        first = vera.tick()
        self.assertGreater(first.mobius["lattice"]["bias"]["offered"].get("ghost", 1.0), 1.0)

        report = first
        for _ in range(80):
            report = vera.tick()

        self.assertEqual(vera.lattice.activation("ghost"), 0.0, "an unreinforced concept must decay away")
        self.assertNotIn("ghost", report.mobius["lattice"]["bias"]["offered"])
        self.assertNotIn("ghost", vera.state()["lattice"]["bias"])


if __name__ == "__main__":
    unittest.main()
