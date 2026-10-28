"""One tick, one commit: the journal makes the store set atomic.

The failure this module exists to prevent is concrete: before 5.2.16 the tick
wrote ``causal.json``, then ``body.json``, then the lifecycle and the rest. A
crash between the body rename and the lifecycle rename left a body at tick N
and memory records at N-1 — the tick had happened, and its memories were gone.

These tests pin the replacement contract:

* staging renders every store into one file and that rename is the commit;
* a crash during the apply leaves a journal that the next ``build`` replays,
  landing every store on the staged tick;
* applying the same journal twice is byte-identical, because an entry is a
  snapshot and not a delta;
* an unreadable or future-version journal is kept and reported, never applied
  over good stores.

The bytes are asserted directly, not just the objects: the existing
``causal.json`` byte-identity guarantee has to keep meaning something.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from vera_bishop import JournalError, TickJournal, build
from vera_bishop.sandbox.world import default_world

#: Stores whose file carries the tick they describe, and the key it is under.
#: Stores whose file carries the tick they describe, and the key it is under.
#: ``association.json`` is deliberately absent: it only advances on a tick that
#: produced an outcome, so its clock may lag the commit without losing a write.
TICK_KEYS = {
    "body.json": "tick",
    "memory_lifecycle.json": "tick",
    "intentions.json": "last_tick",
    "adaptation.json": "last_tick",
    "contradictions.json": "last_tick",
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestJournalUnit(unittest.TestCase):
    def setUp(self) -> None:
        self.homes: list[str] = []

    def tearDown(self) -> None:
        for home in self.homes:
            shutil.rmtree(home, ignore_errors=True)

    def _home(self) -> Path:
        home = Path(tempfile.mkdtemp(prefix="vera-commit-"))
        self.homes.append(str(home))
        return home

    def _staged(self, home: Path, tick: int = 4) -> TickJournal:
        journal = TickJournal(home)
        journal.stage(tick, {
            "body.json": {"version": 1, "tick": tick, "body": {}},
            "memory_lifecycle.json": {"version": 1, "tick": tick, "records": {}},
        })
        return journal

    def test_staging_is_one_rename_and_leaves_no_temporary(self):
        home = self._home()
        journal = self._staged(home)
        self.assertTrue((home / "tick.json").is_file())
        self.assertEqual(list(home.glob("*.tmp")), [])
        self.assertEqual(journal.read()["tick"], 4)
        self.assertEqual(journal.last.entries, ["body.json", "memory_lifecycle.json"])

    def test_apply_writes_the_staged_text_and_clears_the_journal(self):
        home = self._home()
        journal = self._staged(home, tick=7)
        report = journal.apply()
        self.assertTrue(report.cleared)
        self.assertEqual(report.tick, 7)
        self.assertFalse((home / "tick.json").exists())
        self.assertEqual(json.loads((home / "body.json").read_text())["tick"], 7)
        self.assertEqual(list(home.glob("*.tmp")), [])

    def test_a_cut_short_apply_leaves_a_journal_and_a_mixed_disk(self):
        home = self._home()
        (home / "memory_lifecycle.json").write_text(
            json.dumps({"version": 1, "tick": 4}), encoding="utf-8")
        journal = self._staged(home, tick=7)

        def interrupt(name: str) -> None:
            if name == "memory_lifecycle.json":
                raise IOError("power cut")

        with self.assertRaises(IOError):
            journal.apply(before_write=interrupt)
        self.assertTrue((home / "tick.json").is_file())
        self.assertEqual(json.loads((home / "body.json").read_text())["tick"], 7)
        self.assertEqual(json.loads((home / "memory_lifecycle.json").read_text())["tick"], 4)

        recovered = TickJournal(home).recover()
        self.assertTrue(recovered.ok)
        self.assertEqual(recovered.tick, 7)
        self.assertFalse((home / "tick.json").exists())
        self.assertEqual(json.loads((home / "memory_lifecycle.json").read_text())["tick"], 7)

    def test_replaying_the_same_journal_twice_is_byte_identical(self):
        home = self._home()
        journal = self._staged(home, tick=5)
        journal.apply()
        first = {path.name: digest(path) for path in home.glob("*.json")}

        # Put the exact same journal back and replay it: a crash-recovery path
        # can apply a journal that was already (partly) applied.
        journal.stage(5, {
            "body.json": {"version": 1, "tick": 5, "body": {}},
            "memory_lifecycle.json": {"version": 1, "tick": 5, "records": {}},
        })
        journal.apply()
        second = {path.name: digest(path) for path in home.glob("*.json")}
        self.assertEqual(first, second)

    def test_a_corrupt_journal_is_kept_and_never_applied(self):
        home = self._home()
        (home / "body.json").write_text('{"version": 1, "tick": 9}', encoding="utf-8")
        before = digest(home / "body.json")
        (home / "tick.json").write_text("{not json", encoding="utf-8")

        report = TickJournal(home).recover()
        self.assertFalse(report.ok)
        self.assertIn("unreadable", report.error)
        self.assertTrue((home / "tick.json").exists())
        self.assertEqual(digest(home / "body.json"), before)

    def test_a_future_format_is_refused(self):
        home = self._home()
        (home / "tick.json").write_text(
            json.dumps({"version": 99, "tick": 1, "entries": {}}), encoding="utf-8")
        report = TickJournal(home).recover()
        self.assertFalse(report.ok)
        self.assertIn("unsupported", report.error)
        self.assertTrue((home / "tick.json").exists())

    def test_an_entry_cannot_escape_the_home(self):
        home = self._home()
        journal = TickJournal(home)
        with self.assertRaises(JournalError):
            journal.stage(1, {"../stolen.json": {"version": 1}})
        with self.assertRaises(JournalError):
            journal.stage(1, {"notes.txt": {"version": 1}})
        with self.assertRaises(JournalError):
            journal.stage(1, {"tick.json": {"version": 1}})

    def test_no_home_means_no_journal(self):
        journal = TickJournal(None)
        self.assertFalse(journal.enabled())
        self.assertIsNone(journal.stage(1, {"body.json": {"version": 1}}))
        self.assertTrue(journal.recover().ok)


class TestLoopCommit(unittest.TestCase):
    def setUp(self) -> None:
        self.homes: list[str] = []

    def tearDown(self) -> None:
        for home in self.homes:
            shutil.rmtree(home, ignore_errors=True)

    def _home(self) -> str:
        home = tempfile.mkdtemp(prefix="vera-commit-loop-")
        self.homes.append(home)
        return home

    def _bytes(self, home: str) -> dict[str, str]:
        return {path.name: digest(path)
                for path in Path(home).glob("*.json") if path.name != "tick.json"}

    def test_a_normal_tick_commits_and_clears_the_journal(self):
        home = self._home()
        vera = build(home, world=default_world())
        vera.run(3)
        self.assertFalse((Path(home) / "tick.json").exists())
        self.assertTrue(vera.state()["journal"]["cleared"])
        self.assertEqual(vera.state()["journal"]["tick"], 3)
        self.assertEqual(sorted(vera.state()["journal"]["applied"]),
                         sorted(vera.store_payloads(3)))

    def test_every_store_lands_byte_identically_to_its_own_save(self):
        home = self._home()
        vera = build(home, world=default_world())
        vera.run(13)
        before = self._bytes(home)

        payloads = vera.store_payloads(vera.tick_count)
        journal = TickJournal(home)
        journal.stage(vera.tick_count, payloads)
        journal.apply()
        self.assertEqual(self._bytes(home), before,
                         "the journal's render disagreed with a store's own save")

        # And the render is exactly the shared format, not merely parseable.
        body = json.loads((Path(home) / "body.json").read_text(encoding="utf-8"))
        self.assertEqual(
            json.dumps(body, indent=1, sort_keys=True, ensure_ascii=False),
            (Path(home) / "body.json").read_text(encoding="utf-8"),
        )

    def test_the_stated_gap_is_closed_a_half_applied_tick_is_recovered(self):
        home = self._home()
        vera = build(home, world=default_world())
        vera.run(10)
        settled = vera.tick_count
        real_apply = vera.journal.apply

        def cut_short(*, before_write=None):
            def interrupt(name: str) -> None:
                if name == "memory_lifecycle.json":
                    raise IOError("power cut before the memory write")
            return real_apply(before_write=interrupt)

        vera.journal.apply = cut_short
        with self.assertRaises(IOError):
            vera.tick()

        # The failure the journal exists for: the body says 11, memory says 10.
        self.assertEqual(json.loads((Path(home) / "body.json").read_text())["tick"], settled + 1)
        self.assertEqual(
            json.loads((Path(home) / "memory_lifecycle.json").read_text())["tick"], settled)
        self.assertTrue((Path(home) / "tick.json").is_file())

        again = build(home, world=default_world())
        self.assertTrue(again.journal.last.ok, again.journal.last.to_dict())
        self.assertEqual(again.journal.last.tick, settled + 1)
        self.assertEqual(again.tick_count, settled + 1)
        self.assertFalse((Path(home) / "tick.json").exists())
        for name, key in TICK_KEYS.items():
            data = json.loads((Path(home) / name).read_text(encoding="utf-8"))
            self.assertEqual(data[key], settled + 1,
                             f"{name} did not land on the committed tick")

        # The tick's memory records are the thing the old crash window lost.
        written = [record.written_tick for record in again.lifecycle.records.values()]
        self.assertIn(settled + 1, written,
                      "the journal restored the clock but not the tick's records")
        self.assertEqual(again.tick().tick, settled + 2)

    def test_a_crash_before_staging_loses_the_tick_cleanly(self):
        home = self._home()
        vera = build(home, world=default_world())
        vera.run(6)
        before = self._bytes(home)

        def power_cut(*_args, **_kwargs):
            raise IOError("power cut before the journal")

        vera.journal.stage = power_cut
        with self.assertRaises(IOError):
            vera.tick()
        self.assertFalse((Path(home) / "tick.json").exists())
        self.assertEqual(self._bytes(home), before,
                         "an uncommitted tick changed a store on disk")

    def test_the_recovered_tick_is_not_replayed(self):
        home = self._home()
        vera = build(home, world=default_world())
        vera.run(8)
        staged = vera.tick_count + 1
        real_apply = vera.journal.apply

        def cut_short(*, before_write=None):
            def interrupt(name: str) -> None:
                if name == "points.json":
                    raise IOError("power cut")
            return real_apply(before_write=interrupt)

        vera.journal.apply = cut_short
        with self.assertRaises(IOError):
            vera.tick()

        again = build(home, world=default_world())
        self.assertEqual(again.tick_count, staged)
        again.tick()
        self.assertEqual(again.tick_count, staged + 1)
        self.assertFalse((Path(home) / "tick.json").exists())


if __name__ == "__main__":
    unittest.main()
