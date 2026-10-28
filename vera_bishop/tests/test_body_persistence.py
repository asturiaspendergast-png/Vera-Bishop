"""The body outlives the process, and the commit order survives a crash.

Before this store, position, energy and damage were rebuilt from constants on
every launch; a burn survived as evidence and a lesson but not as a limp. These
tests hold the two claims that matter:

* a restarted body wakes where it stopped, with the same energy and the same
  injuries on the same healing schedule;
* the tick's stores are committed as one set by ``trunk/commit.py``. A crash
  before the journal is staged leaves the previous tick whole; a crash during
  the apply is recovered from the journal, so the committed tick is never
  replayed and its memory records are never lost.

A fresh home must also be untouched: no store on disk, defaults in memory, and
a first tick that writes the file only at the end.
"""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from vera_bishop import BodyStore, build
from vera_bishop.bark.contracts import ActionType, BodyState
from vera_bishop.branches.expression.anatomy import Anatomy
from vera_bishop.sandbox.world import Thing, World, default_world


def hot_room() -> World:
    """One hot solid thing: the only interesting candidate is contact."""
    world = World(ambient_light=0.5, humidity=0.5, temperature=0.5)
    world.add_thing(Thing("hearth_stone", 1.1, 1.0, brightness=0.5, contrast=0.5,
                          saturation=0.3, solid=True, heat=0.9))
    return world


class TestBodyPersistence(unittest.TestCase):
    def setUp(self) -> None:
        self.homes: list[str] = []

    def tearDown(self) -> None:
        for home in self.homes:
            shutil.rmtree(home, ignore_errors=True)

    # -- helpers -------------------------------------------------------------
    def _home(self) -> str:
        home = tempfile.mkdtemp(prefix="vera-body-")
        self.homes.append(home)
        return home

    def _loop(self, home: str | None = None, world: World | None = None):
        home = home or self._home()
        return home, build(home, world=world if world is not None else default_world())

    def _body(self, vera) -> dict:
        return {
            "x": round(vera.body.x, 6),
            "y": round(vera.body.y, 6),
            "facing": round(vera.body.facing, 6),
            "energy": round(vera.body.energy, 6),
            "pose": vera.body.pose,
        }

    def _burn_tick(self, vera, limit: int = 10) -> int:
        """Run until the world hurts her, and return that tick's number."""
        for _ in range(limit):
            report = vera.tick()
            if report.intent.action is ActionType.TOUCH and report.result.harm > 0:
                return report.tick
        self.fail(f"no harmful contact within {limit} ticks")

    def _evidence(self, vera) -> list[dict]:
        link = vera.scaffold.causal.get("touch:hearth_stone", "harm")
        return [] if link is None else [item.to_dict() for item in link.evidence]

    # -- (1) where she was ---------------------------------------------------
    def test_a_restart_wakes_where_she_stopped(self):
        home, vera = self._loop()
        vera.run(12)
        before, tick = self._body(vera), vera.tick_count
        committed = json.loads((Path(home) / "body.json").read_text(encoding="utf-8"))
        self.assertEqual(committed["tick"], tick)
        self.assertEqual(committed["version"], 1)

        again = build(home, world=default_world())
        self.assertEqual(again.tick_count, tick)
        self.assertEqual(self._body(again), before)
        self.assertEqual(again.tick().tick, tick + 1)

    # -- (2) what was broken -------------------------------------------------
    def test_damage_survives_the_restart_on_its_healing_schedule(self):
        home, vera = self._loop()
        vera.avatar.injure(300.0, joint="wrist_r")   # fracture: locked, heals late
        vera.avatar.injure(60.0, joint="ankle_l")    # sprain: heals early
        vera.tick()
        before = [injury.to_dict() for injury in vera.avatar.anatomy.injuries]
        self.assertEqual({item["severity"] for item in before}, {"fracture", "sprain"})
        pain, locked = vera.avatar.anatomy.pain, set(vera.avatar.anatomy.locked)

        again = build(home, world=default_world())
        self.assertEqual([injury.to_dict() for injury in again.avatar.anatomy.injuries], before)
        self.assertAlmostEqual(again.avatar.anatomy.pain, pain, places=6)
        self.assertEqual(set(again.avatar.anatomy.locked), locked)

        # Heal times are absolute ticks, and the actuator clock comes back with
        # them, so a restarted sprain heals on the date it was given rather than
        # waiting forever for a tick the new process has already passed.
        sprain = next(i for i in again.avatar.anatomy.injuries if i.severity.value == "sprain")
        self.assertIsNotNone(sprain.healed_at)
        for _ in range((sprain.healed_at or 0) + 10):
            if sprain.healed:
                break
            again.tick()
        self.assertTrue(sprain.healed, "the healing schedule did not survive the restart")
        self.assertIn("wrist_r", again.avatar.anatomy.locked,
                      "the fracture healed on the sprain's schedule")

    # -- (3) a fresh home is untouched ---------------------------------------
    def test_a_fresh_home_keeps_the_defaults_and_writes_nothing_early(self):
        home, vera = self._loop()
        self.assertFalse((Path(home) / "body.json").exists())
        self.assertEqual((vera.body.x, vera.body.y), (1.0, 1.0))
        self.assertAlmostEqual(vera.body.energy, 0.85)
        self.assertEqual(vera.avatar.anatomy.injuries, [])

        vera.tick()
        self.assertTrue((Path(home) / "body.json").is_file())

    # -- (4) the file itself -------------------------------------------------
    def test_the_commit_is_atomic_and_repeatable(self):
        home = self._home()
        store = BodyStore.open(home)
        body = BodyState(x=2.5, y=3.5, facing=45.0, energy=0.42, pose="walk")
        anatomy = Anatomy()
        first_path = store.commit(body, anatomy, 7)
        first = first_path.read_bytes()
        store.commit(body, anatomy, 7)
        self.assertEqual(first_path.read_bytes(), first)
        self.assertFalse(first_path.with_name(first_path.name + ".tmp").exists())
        reopened = BodyStore.open(home)
        live, live_anatomy = BodyState(), Anatomy()
        self.assertTrue(reopened.restore(live, live_anatomy))
        self.assertEqual(live_anatomy.injuries, [])
        self.assertEqual((round(live.x, 6), round(live.y, 6)), (2.5, 3.5))
        self.assertEqual((round(live.energy, 6), live.pose), (0.42, "walk"))

    def test_a_newer_format_is_refused_rather_than_half_read(self):
        home = self._home()
        (Path(home) / "body.json").write_text(json.dumps({"version": 99, "tick": 1}),
                                              encoding="utf-8")
        with self.assertRaises(ValueError):
            build(home, world=default_world())

    # -- (5) crash during the apply: the committed tick is recovered ---------
    def test_a_committed_tick_is_recovered_when_the_apply_is_cut_short(self):
        home, vera = self._loop()
        vera.run(5)
        settled = vera.tick_count
        before = self._body(vera)

        # The body has landed but the lifecycle file has not: the window the
        # journal exists to close. The journal is already staged at this point,
        # so the tick is committed even though its files are half-applied.
        real_apply = vera.journal.apply

        def cut_short(*, before_write=None):
            def interrupt(name):
                if name == "memory_lifecycle.json":
                    raise IOError("power cut before the lifecycle write")
            return real_apply(before_write=interrupt)

        vera.journal.apply = cut_short
        with self.assertRaises(IOError):
            vera.tick()
        crashed = self._body(vera)
        self.assertNotEqual(crashed["energy"], before["energy"])

        on_disk = json.loads((Path(home) / "body.json").read_text(encoding="utf-8"))
        self.assertEqual(on_disk["tick"], settled + 1)
        saved_clock = json.loads((Path(home) / "memory_lifecycle.json").read_text(encoding="utf-8"))
        self.assertEqual(saved_clock["tick"], settled,
                         "the fixture did not actually lose the lifecycle write")
        self.assertTrue((Path(home) / "tick.json").is_file())

        again = build(home, world=default_world())
        self.assertEqual(again.tick_count, settled + 1, "the committed tick was replayed")
        self.assertEqual(self._body(again), crashed)
        self.assertFalse((Path(home) / "tick.json").exists(),
                         "the journal was not cleared after recovery")
        recovered = json.loads((Path(home) / "memory_lifecycle.json").read_text(encoding="utf-8"))
        self.assertEqual(recovered["tick"], settled + 1,
                         "the journal did not restore the memory file it staged")
        self.assertEqual(again.tick().tick, settled + 2)

    # -- (6) crash before the commit: the evidence is not lost or doubled ----
    def test_a_crash_before_the_commit_replays_the_tick_without_losing_evidence(self):
        # Learn which tick burns her on a clean run, so the crash can be aimed.
        first_home, clean = self._loop(world=hot_room())
        burn_tick = self._burn_tick(clean)
        clean_evidence = self._evidence(clean)
        self.assertEqual(len(clean_evidence), 1)

        # An identical run, with staging failing on that exact tick. Nothing of
        # the tick is committed, so the journal does not exist and the stores
        # still describe the previous tick.
        home, wounded = self._loop(world=hot_room())

        def power_cut(*_args, **_kwargs):
            raise IOError("power cut before the journal was staged")

        for _ in range(burn_tick - 1):
            wounded.tick()
        start_of_burn = self._body(wounded)
        wounded.journal.stage = power_cut
        with self.assertRaises(IOError):
            wounded.tick()
        # The tick learned in memory, but nothing was committed: no journal, and
        # the evidence is not on disk to outlive the process.
        self.assertFalse((Path(home) / "tick.json").exists())

        # The restart resumes one tick earlier, on the body the tick began with.
        again = build(home, world=hot_room())
        self.assertEqual(again.tick_count, burn_tick - 1)
        self.assertEqual(self._body(again), start_of_burn)
        self.assertEqual(self._evidence(again), [],
                         "an uncommitted tick left evidence on disk")

        # The replay is that tick's first commit. The choice may differ from the
        # clean run (habituation, "already touched" and the lattice are per-run
        # by design), so the burn can land a tick later. What must hold is that
        # it is recorded exactly once, at the tick that produced it, and that
        # the tick is committed.
        replay = again.tick()
        self.assertEqual(replay.tick, burn_tick)
        for _ in range(4):
            if self._evidence(again):
                break
            replay = again.tick()
        evidence = self._evidence(again)
        self.assertEqual(len(evidence), 1, "the burn was lost or doubled")
        self.assertEqual(evidence[0]["timestamp"], float(replay.tick),
                         "the evidence was stamped with a tick that did not burn")
        committed = json.loads((Path(home) / "body.json").read_text(encoding="utf-8"))
        self.assertEqual(committed["tick"], replay.tick,
                         "the replayed tick was never committed")
        self.assertFalse((Path(home) / "tick.json").exists())


if __name__ == "__main__":
    unittest.main()
