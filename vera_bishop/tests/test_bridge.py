"""Bridge Trace Contract v0: one verb, one trace, both ends agreeing.

The failure this guards against is the one the roadmap recorded for months —
"specified, never implemented". A bridge that cannot be audited is a function
call with a story attached, so every test here is about the record: that it
exists, that it is honest about failure, that it survives a restart, and that
it cannot grow without bound.
"""
from __future__ import annotations

import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from vera_bishop.trunk import bridge as bridge_module
from vera_bishop.trunk.bridge import CONTRACT, Bridge


class BridgeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="vera-bridge-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = Path(self.tmp)
        self.tick = 0

    def make(self) -> Bridge:
        b = Bridge(self.home / "bridge", tick_source=lambda: self.tick)
        b.register("poke", lambda times=1: f"poked {times}x", summary="poke")
        b.register("boom", self._boom)
        return b

    def _boom(self) -> str:
        raise RuntimeError("deliberate")

    def log_lines(self) -> list[dict]:
        path = self.home / "bridge" / "trace.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


class TestOneVerbOneTrace(BridgeCase):
    def test_a_verb_round_trips_and_leaves_exactly_one_trace(self):
        b = self.make()
        result = b.call("poke", times=3)
        self.assertTrue(result.ok)
        self.assertEqual(result.text, "poked 3x")
        self.assertEqual(result.trace.status, "ok")
        self.assertEqual(result.trace.contract, CONTRACT)
        self.assertEqual(len(self.log_lines()), 1)
        on_disk = self.log_lines()[0]
        self.assertEqual(on_disk["trace_id"], result.trace.trace_id)
        self.assertEqual(on_disk["args"], {"times": "3"})

    def test_a_refused_verb_is_recorded_too(self):
        b = self.make()
        result = b.call("dance")
        self.assertFalse(result.ok)
        self.assertEqual(result.trace.status, "refused")
        self.assertIn("unknown verb", result.text)
        self.assertEqual([r["status"] for r in self.log_lines()], ["refused"])

    def test_a_failing_handler_is_recorded_with_its_cause(self):
        b = self.make()
        result = b.call("boom")
        self.assertFalse(result.ok)
        self.assertEqual(result.trace.status, "failed")
        self.assertIn("RuntimeError: deliberate", result.text)
        self.assertEqual(self.log_lines()[0]["status"], "failed")

    def test_the_tick_is_read_after_the_handler(self):
        b = self.make()
        b.register("advance", lambda: self._advance())
        self.tick = 0
        result = b.call("advance")
        self.assertEqual(result.trace.tick, 7,
                         "a trace should say where the call left her, not where it found her")

    def _advance(self) -> str:
        self.tick += 7
        return "advanced"


class TestTheTraceIsDeterministic(BridgeCase):
    def test_ids_are_a_counter_so_two_runs_agree(self):
        first = self.make()
        first.call("poke")
        first.call("poke", times=2)
        second = self.make()  # same home: continues the same counter
        second.call("poke")
        self.assertEqual([t.trace_id for t in first.traces], ["t0001", "t0002"])
        self.assertEqual(second.traces[0].trace_id, "t0003")

    def test_two_fresh_homes_produce_the_same_ids(self):
        a = self.make()
        a.call("poke")
        other = Path(self.tmp) / "other"
        b = Bridge(other / "bridge", tick_source=lambda: 0)
        b.register("poke", lambda times=1: f"poked {times}x")
        b.call("poke")
        self.assertEqual(a.traces[0].trace_id, b.traces[0].trace_id)

    def test_audit_survives_a_restart(self):
        """A second session must be able to audit the first session's crossings."""
        first = self.make()
        first.call("poke")
        first.call("poke", times=2)

        second = self.make()
        self.assertEqual(second.traces, [], "a fresh bridge starts with nothing in memory")
        audited = second.audit(5)
        self.assertEqual([r["trace_id"] for r in audited], ["t0002", "t0001"])
        self.assertEqual(audited[0]["verb"], "poke")

    def test_a_restart_continues_the_counter_and_keeps_the_old_trace(self):
        first = self.make()
        first.call("poke")
        first_id = first.traces[0].trace_id
        del first

        second = self.make()
        self.assertEqual(second.call("poke").trace.trace_id, "t0002")
        recovered = second.trace(first_id)
        self.assertIsNotNone(recovered, "a trace written before a restart must still resolve")
        self.assertEqual(recovered["verb"], "poke")


class TestTheLogIsBoundedAndOrdered(BridgeCase):
    def test_audit_is_newest_first_and_filterable(self):
        b = self.make()
        b.register("other", lambda: "x")
        b.call("poke")
        b.call("other")
        b.call("poke")
        ids = [r["trace_id"] for r in b.audit(2)]
        self.assertEqual(ids, ["t0003", "t0002"])
        self.assertEqual([r["verb"] for r in b.audit(5, verb="poke")], ["poke", "poke"])

    def test_the_log_is_trimmed_and_ids_never_repeat(self):
        with mock.patch.object(bridge_module, "MAX_TRACES", 4):
            b = self.make()
            for _ in range(9):
                b.call("poke")
            self.assertLessEqual(len(b.traces), 4)
            self.assertLessEqual(len(self.log_lines()), 4)
            highest = max(int(r["trace_id"][1:]) for r in self.log_lines())
            self.assertEqual(highest, 9)

        reopened = self.make()
        self.assertEqual(reopened.call("poke").trace.trace_id, "t0010",
                         "a trimmed log must not hand out an id that was already used")

    def test_no_threads_no_timers_no_network(self):
        source = Path(bridge_module.__file__).read_text(encoding="utf-8")
        for forbidden in ("import threading", "import socket", "import asyncio",
                          "import subprocess", "threading.Timer", "import requests"):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
