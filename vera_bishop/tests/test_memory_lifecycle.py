"""Memory — the lifecycle, tested against its own rules.

The rules, in the order they matter:

1. A memory is written verbatim and can be read verbatim at once.
2. Every level stores strictly fewer bytes than the level above it.
3. A degraded recall is an approximation with a measured fidelity below 1.0.
4. Nothing is ever deleted: the residue always remains and still names the event.
5. Recalling slows decay, and the second recall slows it more than the first.
6. Force-recall is effortful, never lossless, and returns less each time.
7. The same seed and tick sequence produce identical output.
8. A new process over the same file keeps the level and the decay clock.
9. The running loop writes real experiences and rehearses what it sees.

The store has no wall clock. Every test supplies ticks, which is why the numbers
here are exact rather than approximate.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from vera_bishop import build
from vera_bishop.bark.contracts import ActionType, Intent, Percept, PerceptSet, SenseName
from vera_bishop.branches.action.executive import Executive
from vera_bishop.branches.expression.voice import Voice
from vera_bishop.branches.memory.codex_bridge import CodexBridge
from vera_bishop.branches.memory.lifecycle import (
    GIST,
    LEVEL_NAMES,
    RESIDUE,
    TRACE,
    VERBATIM,
    LifeRecord,
    MemoryLifecycle,
    fidelity,
    residue_text,
    to_gist,
    to_trace,
)
from vera_bishop.sandbox.world import default_world
from vera_bishop.trunk.loop import VeraLoop

ROOT = Path(__file__).resolve().parents[2]


def write_one(store: MemoryLifecycle, *, tick: int = 0) -> LifeRecord:
    return store.write(kind="percept", subject="cat", verb="saw",
                       detail="at (3.1, 2.0)", salience=0.5, tick=tick)


class TestCompressionLevels(unittest.TestCase):
    def test_a_memory_is_verbatim_at_birth(self):
        store = MemoryLifecycle(seed=7)
        record = write_one(store)
        self.assertEqual(record.level, VERBATIM)
        self.assertEqual(record.text, "saw cat — at (3.1, 2.0)")
        recall = store.recall(record.record_id)
        self.assertEqual(recall.content, record.text)
        self.assertEqual(recall.level_name, "verbatim")
        self.assertEqual(fidelity(record.text, recall.content), 1.0)

    def test_every_level_holds_strictly_fewer_bytes(self):
        store = MemoryLifecycle(seed=7)
        record = write_one(store)
        texts = [record.text]
        while store.compress(record.record_id):
            texts.append(record.text)
        self.assertEqual(len(texts), len(LEVEL_NAMES))
        sizes = [len(text.encode("utf-8")) for text in texts]
        for larger, smaller in zip(sizes, sizes[1:]):
            self.assertLess(smaller, larger, f"no shrinkage: {texts}")
        self.assertEqual(texts[-1], "cat|t0")
        self.assertTrue(all(text.strip() for text in texts), "a level went silent")

    def test_compression_is_one_way(self):
        store = MemoryLifecycle(seed=7)
        record = write_one(store)
        original = record.text
        for _ in range(len(LEVEL_NAMES) - 1):
            self.assertTrue(store.compress(record.record_id))
        self.assertFalse(store.compress(record.record_id), "the floor was compressed")
        self.assertEqual(record.level, RESIDUE)
        self.assertNotIn(original, record.text)
        self.assertIn("cat", record.text)

    def test_helpers_build_levels_from_their_own_text(self):
        text = "saw cat — at (3.1, 2.0)"
        gist = to_gist(text, minimum=8)
        trace = to_trace(gist, minimum=7)
        residue = residue_text("cat", 3)
        self.assertLess(len(gist.encode()), len(text.encode()))
        self.assertLess(len(trace.encode()), len(gist.encode()))
        self.assertEqual(residue, "cat|t3")


class TestDecay(unittest.TestCase):
    def test_levels_arrive_in_order_and_lose_fidelity(self):
        store = MemoryLifecycle(seed=7)
        record = write_one(store)
        original = record.text
        seen: dict[int, tuple[int, float, str]] = {record.level: (store.tick, 1.0, record.text)}
        for tick in range(1, 250):
            store.advance(1)
            if record.level not in seen:
                seen[record.level] = (store.tick, fidelity(original, record.text), record.text)
        self.assertEqual(sorted(seen), [VERBATIM, GIST, TRACE, RESIDUE])
        ticks = [seen[level][0] for level in sorted(seen)]
        self.assertEqual(ticks, sorted(ticks), "levels arrived out of order")
        for level in (GIST, TRACE, RESIDUE):
            self.assertLess(seen[level][1], 1.0,
                            f"{LEVEL_NAMES[level]} claims to be the original")
        self.assertGreater(seen[GIST][1], seen[RESIDUE][1],
                           "the gist should carry more of the event than the residue")

    def test_nothing_is_ever_absent(self):
        store = MemoryLifecycle(seed=7)
        record = write_one(store)
        original = record.text
        store.advance(5000)
        self.assertEqual(len(store), 1, "a record disappeared")
        stored = store.get(record.record_id)
        self.assertIsNotNone(stored)
        self.assertEqual(stored.level, RESIDUE)
        self.assertIn("cat", stored.text)
        self.assertTrue(stored.text.strip())
        recall = store.recall(record.record_id)
        self.assertTrue(recall.content.strip())
        self.assertLess(fidelity(original, recall.content), 1.0)

    def test_salience_resists_decay(self):
        plain = MemoryLifecycle(seed=7)
        vivid = MemoryLifecycle(seed=7)
        dull_record = plain.write(kind="percept", subject="cat", verb="saw", salience=0.1, tick=0)
        vivid_record = vivid.write(kind="percept", subject="cat", verb="saw", salience=1.0, tick=0)
        plain.advance(60)
        vivid.advance(60)
        self.assertGreater(plain.effective_age(dull_record), vivid.effective_age(vivid_record))
        self.assertGreaterEqual(plain.level_for(dull_record), vivid.level_for(vivid_record))


class TestReinforcement(unittest.TestCase):
    def test_rehearsal_leaves_a_fuller_memory(self):
        plain = MemoryLifecycle(seed=7)
        kept = MemoryLifecycle(seed=7)
        plain_record = write_one(plain)
        kept_record = write_one(kept)
        for tick in range(1, 121):
            plain.advance(1)
            kept.advance(1)
            if tick in (20, 40, 60):
                kept.recall(kept_record.record_id, tick=kept.tick)
        self.assertEqual(plain_record.rehearsals, 0)
        self.assertEqual(kept_record.rehearsals, 3)
        self.assertLess(kept.effective_age(kept_record), plain.effective_age(plain_record))
        self.assertLess(kept_record.level, plain_record.level,
                        "rehearsal should have held the memory above the unrehearsed twin")

    def test_the_second_recall_slows_decay_more_than_the_first(self):
        store = MemoryLifecycle(seed=7)
        record = write_one(store)
        store.advance(20)
        store.recall(record.record_id)
        first_resistance = store.resistance(record)
        store.advance(40)
        first = store.effective_age(record)
        store.recall(record.record_id)
        second_resistance = store.resistance(record)
        store.advance(40)
        second = store.effective_age(record)
        self.assertLess(second, first,
                        "a second recall did not decelerate the same interval")
        self.assertGreater(second_resistance, first_resistance)

    def test_reading_is_rehearsal(self):
        store = MemoryLifecycle(seed=7)
        record = write_one(store)
        before = record.rehearsals
        store.recall(record.record_id)
        self.assertEqual(record.rehearsals, before + 1)
        self.assertEqual(record.last_recalled, store.tick)


class TestForceRecall(unittest.TestCase):
    def _residue(self) -> tuple[MemoryLifecycle, LifeRecord, str]:
        store = MemoryLifecycle(seed=7)
        record = write_one(store)
        original = record.text
        store.advance(400)
        self.assertEqual(record.level, RESIDUE)
        return store, record, original

    def test_force_recall_is_effortful_and_never_lossless(self):
        store, record, original = self._residue()
        effort_before = store.effort
        recall = store.force_recall(record.record_id)
        self.assertTrue(recall.reconstructed)
        self.assertNotEqual(recall.content, original)
        self.assertLess(fidelity(original, recall.content), 1.0)
        self.assertGreater(recall.cost, 0.0)
        self.assertAlmostEqual(store.effort, effort_before - recall.cost)
        self.assertGreater(record.effort_spent, 0.0)

    def test_force_recall_does_not_write_the_memory_back(self):
        store, record, _ = self._residue()
        stored = record.text
        store.force_recall(record.record_id)
        self.assertEqual(record.text, stored, "force-recall silently restored bytes")
        self.assertEqual(record.level, RESIDUE)

    def test_repeated_force_recall_costs_more_and_returns_less(self):
        store, record, original = self._residue()
        rows = []
        for _ in range(3):
            recall = store.force_recall(record.record_id)
            rows.append((recall.cost, fidelity(original, recall.content), recall.content))
            store.advance(4)  # effort regenerates, so the next attempt is affordable
        costs = [row[0] for row in rows]
        scores = [row[1] for row in rows]
        self.assertEqual(costs, sorted(costs))
        self.assertEqual(len(set(costs)), len(costs), "each attempt should cost more")
        self.assertTrue(all(b <= a for a, b in zip(scores, scores[1:])),
                        f"an attempt improved: {scores}")
        self.assertTrue(all(score < 1.0 for score in scores))
        self.assertEqual(len({row[2] for row in rows}), len(rows),
                         "every attempt returned the same sentence")

    def test_force_recall_refuses_when_effort_is_gone(self):
        store, record, _ = self._residue()
        store.effort = 0.0
        recall = store.force_recall(record.record_id)
        self.assertFalse(recall.ok)
        self.assertIn("effort", recall.reason)
        self.assertEqual(record.force_count, 0, "a refused attempt was charged")
        self.assertEqual(recall.content, record.text)

    def test_force_recall_of_a_verbatim_memory_returns_it_whole(self):
        store = MemoryLifecycle(seed=7)
        record = write_one(store)
        recall = store.force_recall(record.record_id)
        self.assertFalse(recall.reconstructed)
        self.assertEqual(recall.content, record.text)
        self.assertEqual(fidelity(record.text, recall.content), 1.0)


class TestDeterminism(unittest.TestCase):
    @staticmethod
    def _run(seed: int) -> MemoryLifecycle:
        store = MemoryLifecycle(seed=seed)
        for index in range(4):
            store.write(kind="percept", subject=f"thing{index}", verb="saw",
                        detail=f"at ({index}.0, 2.0)", salience=0.5, tick=index)
        store.advance(200)
        for record in list(store.records.values())[:2]:
            store.recall(record.record_id)
        store.advance(40)
        return store

    def test_the_same_seed_and_ticks_produce_identical_memories(self):
        first, second = self._run(11), self._run(11)
        self.assertEqual(first.to_dict(), second.to_dict())
        for record_id in first.records:
            self.assertEqual(first.recall(record_id).content,
                             second.recall(record_id).content)
            self.assertEqual(first.effective_age(first.get(record_id)),
                             second.effective_age(second.get(record_id)))

    def test_a_different_seed_names_records_differently(self):
        first, second = self._run(11), self._run(12)
        self.assertNotEqual(list(first.records), list(second.records))
        self.assertEqual([record.text for record in first.records.values()],
                         [record.text for record in second.records.values()])

    def test_the_store_has_no_wall_clock(self):
        source = ROOT / "vera_bishop/branches/memory/lifecycle.py"
        if not source.exists():
            self.skipTest("repository root not found")
        text = source.read_text(encoding="utf-8")
        self.assertNotIn("import time", text)
        self.assertNotIn("time.time", text)


class TestPersistence(unittest.TestCase):
    PHASE_ONE = """
import json, sys
from vera_bishop.branches.memory.lifecycle import MemoryLifecycle
home = sys.argv[1]
store = MemoryLifecycle(seed=5, path=home + "/memory_lifecycle.json")
record = store.write(kind="percept", subject="cat", verb="saw",
                     detail="at (9.0, 9.0)", salience=0.5, tick=0)
store.advance(200)
store.save()
print(json.dumps({"id": record.record_id, "tick": store.tick, "level": record.level,
                  "anchor": record.anchor, "text": record.text,
                  "age": store.effective_age(record)}))
"""
    PHASE_TWO = """
import json, sys
from vera_bishop.branches.memory.lifecycle import MemoryLifecycle
home, record_id = sys.argv[1], sys.argv[2]
store = MemoryLifecycle.open(home)
record = store.get(record_id)
print(json.dumps({"id": record.record_id, "tick": store.tick, "level": record.level,
                  "anchor": record.anchor, "text": record.text,
                  "age": store.effective_age(record)}))
"""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="vera-lifecycle-restart-")

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def _phase(self, code: str, *args: str) -> dict:
        result = subprocess.run(
            [sys.executable, "-c", code, *args],
            cwd=str(ROOT), capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout.strip().splitlines()[-1])

    def test_a_new_process_keeps_level_anchor_and_text(self):
        before = self._phase(self.PHASE_ONE, self.home)
        after = self._phase(self.PHASE_TWO, self.home, before["id"])
        self.assertEqual(before, after)
        self.assertGreater(before["level"], 0, "nothing had degraded, so nothing was proven")
        self.assertGreater(before["tick"], 0)

    def test_the_saved_file_is_the_memory(self):
        self._phase(self.PHASE_ONE, self.home)
        path = Path(self.home) / "memory_lifecycle.json"
        self.assertTrue(path.is_file())
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["version"], 1)
        self.assertEqual(len(data["records"]), 1)
        self.assertGreaterEqual(data["records"][0]["level"], 1)


class AlwaysSpeak(Executive):
    """A decision source that always speaks, so the utterance path is testable."""

    def decide(self, *, tick: int, percepts: PerceptSet, attention, affect,
               verdict=None, body_position=(0.0, 0.0), memory_hits: int = 0, cues=(),
               rehearsal=None, reliability=None, adaptation=None, associations=None,
               conflicts=None, known=None, suppressed=None, goals=None,
               remembered=None, objection=None):
        return Intent(ActionType.SPEAK, target="Tom", parameters={"text": ""},
                      reason="test: always speak", confidence=0.6)


class TestVoiceCarriesWhatIsLeft(unittest.TestCase):
    def _intent(self) -> Intent:
        return Intent(ActionType.SPEAK, target="Tom", parameters={"text": ""}, reason="test")

    def _percepts(self) -> PerceptSet:
        return PerceptSet([Percept(SenseName.SIGHT, "cat", salience=0.8)])

    def test_no_memory_means_no_added_clause(self):
        voice = Voice(max_words=80)
        text = voice.say(self._intent(), self._percepts(), {}, "neutral")
        self.assertNotIn("I remember", text)
        self.assertIn("cat", text)

    def test_a_verbatim_memory_adds_nothing(self):
        voice = Voice(max_words=80)
        memory = SimpleNamespace(level=VERBATIM, content="saw cat — at (3.1, 2.0)")
        text = voice.say(self._intent(), self._percepts(), {}, "neutral", memory=memory)
        self.assertNotIn("I remember", text)

    def test_a_degraded_memory_is_spoken_as_what_is_left(self):
        voice = Voice(max_words=80)
        memory = SimpleNamespace(level=RESIDUE, content="cat|t4")
        text = voice.say(self._intent(), self._percepts(), {}, "neutral", memory=memory)
        self.assertIn("I remember it thin: cat|t4", text)


class TestLoopIntegration(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="vera-lifecycle-loop-")

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_real_ticks_write_real_memories(self):
        veral = build(self.home, world=default_world())
        for _ in range(6):
            report = veral.tick()
            life = report.mobius["memory"]["lifecycle"]
            self.assertIn("levels", life)
            self.assertEqual(sum(life["levels"].values()), life["records"])
        stats = veral.state()["lifecycle"]
        self.assertGreaterEqual(stats["records"], 6)
        self.assertEqual(sum(stats["levels"].values()), stats["records"])
        self.assertGreater(stats["rehearsed"], 0, "nothing was ever recalled from the lifecycle")
        self.assertGreater(stats["bytes"], 0)

    def test_memory_written_by_the_loop_survives_a_restart(self):
        first = build(self.home, world=default_world())
        for _ in range(5):
            first.tick()
        original = first.lifecycle.to_dict()
        second = build(self.home, world=default_world())
        self.assertEqual(second.tick_count, 5)
        self.assertEqual(second.lifecycle.tick, 5)
        self.assertEqual(second.lifecycle.to_dict()["records"], original["records"])
        self.assertEqual(second.state()["lifecycle"]["levels"], first.state()["lifecycle"]["levels"])
        report = second.tick()
        self.assertEqual(report.tick, 6)

    def test_a_thin_memory_changes_what_she_says_for_real(self):
        veral = build(self.home, world=default_world())
        keys: list[tuple[str, int]] = []
        texts: list[str] = []
        for _ in range(160):
            report = veral.tick()
            if report.intent.action is not ActionType.SPEAK or report.intent.target != "memory":
                continue
            recalled = report.mobius["memory"]["lifecycle"]["rehearsed"]
            keys.append((recalled["record_id"], recalled["level"]))
            texts.append(report.intent.parameters.get("text", ""))
        self.assertTrue(texts, "a thin memory never became something she said")
        self.assertIn("I remember it thin:", texts[0])
        self.assertIn(keys[0][1], {"gist", "trace", "residue"})
        self.assertEqual(len(keys), len(set(keys)),
                         "the same memory was said twice at the same level")

    def test_a_degraded_memory_reaches_her_speech(self):
        lifecycle = MemoryLifecycle(seed=3)
        for subject in ("cat", "lamp", "window_frame", "tea", "bread"):
            lifecycle.write(kind="percept", subject=subject, verb="saw",
                            detail="at (1.0, 1.0)", salience=0.5, tick=0)
        lifecycle.advance(400)
        self.assertEqual(lifecycle.counts()["residue"], 5)
        veral = VeraLoop(default_world(), CodexBridge(self.home), lifecycle=lifecycle,
                         executive=AlwaysSpeak(), voice=Voice(max_words=60))
        report = veral.tick()
        rehearsed = report.mobius["memory"]["lifecycle"]["rehearsed"]
        self.assertIsNotNone(rehearsed, "nothing visible had a memory to rehearse")
        self.assertEqual(rehearsed["level"], "residue")
        text = report.intent.parameters.get("text", "")
        self.assertIn("I remember it thin:", text)
        self.assertIn(rehearsed["content"], text)
        self.assertEqual(report.intent.action, ActionType.SPEAK)


class TestThinMemoryDecision(unittest.TestCase):
    """The executive rule that turns a degraded recall into an action."""

    def setUp(self):
        self.executive = Executive(rooms={})
        self.percepts = PerceptSet([Percept(SenseName.SIGHT, "cat", salience=0.5)])
        self.affect = {"energy": 1.0, "caution": 0.3, "curiosity": 0.3,
                       "sociability": 0.2, "threat": 0.0}

    def _decide(self, tick: int, rehearsal=None) -> Intent:
        return self.executive.decide(
            tick=tick, percepts=self.percepts, attention=self.percepts.percepts,
            affect=self.affect, rehearsal=rehearsal,
        )

    def test_a_degraded_memory_is_said_out_loud(self):
        recall = SimpleNamespace(level=TRACE, level_name="trace", content="cat|t3",
                                 record_id="abc")
        intent = self._decide(1, recall)
        self.assertEqual(intent.action, ActionType.SPEAK)
        self.assertEqual(intent.target, "memory")
        self.assertTrue(intent.reason.startswith("memory:"), intent.reason)
        self.assertEqual(intent.parameters.get("text"), "")

    def test_a_verbatim_memory_does_not_interrupt_the_tick(self):
        recall = SimpleNamespace(level=VERBATIM, level_name="verbatim", content="cat",
                                 record_id="abc")
        intent = self._decide(1, recall)
        self.assertNotEqual(intent.target, "memory")

    def test_the_same_memory_is_not_repeated_inside_the_cooldown(self):
        recall = SimpleNamespace(level=TRACE, level_name="trace", content="cat|t3",
                                 record_id="abc")
        self.assertEqual(self._decide(1, recall).target, "memory")
        self.assertNotEqual(self._decide(2, recall).target, "memory")
        self.assertEqual(self._decide(7, recall).target, "memory")


class TestRecordSerialisation(unittest.TestCase):
    def test_a_record_round_trips_with_its_clock(self):
        record = LifeRecord(record_id="abc", kind="percept", subject="cat", verb="saw",
                            text="saw cat", salience=0.5, written_tick=3,
                            last_recalled=9, rehearsals=2, level=GIST, force_count=1,
                            effort_spent=2.5)
        clone = LifeRecord.from_dict(record.to_dict())
        self.assertEqual(clone, record)
        self.assertEqual(clone.anchor, 9)
        self.assertEqual(clone.level_name, "gist")


if __name__ == "__main__":
    unittest.main()
