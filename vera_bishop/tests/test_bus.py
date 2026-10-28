"""The bus is the only way a tick's parts talk; it has to be exact."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from vera_bishop.trunk.bus import Event, EventBus, EventLog


class TestPublish(unittest.TestCase):
    def setUp(self):
        self.bus = EventBus()

    def test_sequence_starts_at_one_and_counts_up(self):
        first = self.bus.publish("tick")
        second = self.bus.publish("tick")
        self.assertEqual((first.sequence, second.sequence), (1, 2))

    def test_every_event_is_kept_in_history_in_order(self):
        self.bus.publish("perception", {"count": 2})
        self.bus.publish("action", {"ok": True})
        self.assertEqual([e.kind for e in self.bus.history], ["perception", "action"])
        self.assertEqual(self.bus.kinds(), {"perception": 1, "action": 1})

    def test_a_kind_handler_and_the_wildcard_both_hear_it_once(self):
        heard: list[str] = []
        self.bus.subscribe("tick", lambda e: heard.append("kind"))
        self.bus.subscribe("*", lambda e: heard.append("all"))
        self.bus.publish("tick")
        self.assertEqual(heard, ["kind", "all"])

    def test_a_raising_handler_is_recorded_and_does_not_mask_the_tick(self):
        def boom(event: Event) -> None:
            raise RuntimeError("handler broke")

        self.bus.subscribe("tick", boom)
        event = self.bus.publish("tick")
        self.assertEqual(event.kind, "tick")
        self.assertEqual(len(self.bus.errors), 1)
        self.assertIn("handler broke", self.bus.errors[0])

    def test_history_is_capped_and_keeps_the_newest(self):
        bus = EventBus(history=3)
        for index in range(5):
            bus.publish("tick", {"i": index})
        self.assertEqual([e.payload["i"] for e in bus.history], [2, 3, 4])


class TestSubscription(unittest.TestCase):
    def test_unsubscribe_stops_delivery_and_reports_what_it_did(self):
        bus = EventBus()
        heard: list[Event] = []

        def handler(event: Event) -> None:
            heard.append(event)

        bus.subscribe("tick", handler)
        self.assertEqual(bus.subscriber_count("tick"), 1)
        self.assertTrue(bus.unsubscribe("tick", handler))
        bus.publish("tick")
        self.assertEqual(heard, [])
        self.assertEqual(bus.subscriber_count(), 0)

    def test_unsubscribing_an_absent_handler_is_false_not_an_error(self):
        bus = EventBus()
        self.assertFalse(bus.unsubscribe("tick", lambda e: None))
        bus.subscribe("tick", handler := (lambda e: None))
        self.assertTrue(bus.unsubscribe("other", handler) is False)

    def test_subscriber_count_totals_every_kind(self):
        bus = EventBus()
        bus.subscribe("a", lambda e: None)
        bus.subscribe("b", lambda e: None)
        bus.subscribe("b", lambda e: None)
        self.assertEqual(bus.subscriber_count(), 3)
        self.assertEqual(bus.subscriber_count("b"), 2)
        self.assertEqual(bus.subscriber_count("absent"), 0)


class TestEventData(unittest.TestCase):
    def test_to_dict_and_from_dict_round_trip(self):
        event = Event(kind="action", payload={"n": 1}, source="executive", sequence=7)
        again = Event.from_dict(event.to_dict())
        self.assertEqual(again.kind, "action")
        self.assertEqual(again.payload, {"n": 1})
        self.assertEqual(again.source, "executive")
        self.assertEqual(again.sequence, 7)
        self.assertEqual(again.timestamp, event.timestamp)

    def test_from_dict_fills_defaults_for_a_minimal_record(self):
        again = Event.from_dict({"kind": "tick"})
        self.assertEqual(again.source, "trunk")
        self.assertEqual(again.sequence, 0)
        self.assertEqual(again.payload, {})


class TestEventLog(unittest.TestCase):
    def test_attaching_captures_every_kind_once(self):
        bus = EventBus()
        log = EventLog().attach(bus)
        bus.publish("perception")
        bus.publish("attention")
        bus.publish("tick.complete")
        self.assertEqual(
            [event.kind for event in log.snapshot()],
            ["perception", "attention", "tick.complete"],
        )

    def test_save_then_load_preserves_order_payload_and_sequence(self):
        bus = EventBus()
        log = EventLog().attach(bus)
        bus.publish("perception", {"count": 3}, source="big_five")
        bus.publish("tick.complete", {"tick": 9}, source="loop")

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "tick.jsonl"
            written = log.save(path)
            self.assertEqual(written, 2)
            loaded = EventLog.load(path)

        self.assertEqual([e.sequence for e in loaded], [1, 2])
        self.assertEqual([e.kind for e in loaded], ["perception", "tick.complete"])
        self.assertEqual(loaded[0].payload, {"count": 3})
        self.assertEqual(loaded[0].source, "big_five")

    def test_load_skips_blank_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tick.jsonl"
            path.write_text(
                '{"kind": "a"}\n\n{"kind": "b"}\n', encoding="utf-8"
            )
            loaded = EventLog.load(path)
        self.assertEqual([e.kind for e in loaded], ["a", "b"])

    def test_clear_empties_without_detaching(self):
        bus = EventBus()
        log = EventLog().attach(bus)
        bus.publish("a")
        log.clear()
        bus.publish("b")
        self.assertEqual([e.kind for e in log.snapshot()], ["b"])


class TestReplay(unittest.TestCase):
    def test_replay_delivers_without_touching_history_or_sequence(self):
        source = EventBus()
        log = EventLog().attach(source)
        source.publish("perception", {"count": 1})
        source.publish("action", {"ok": True})

        target = EventBus()
        heard: list[str] = []
        target.subscribe("perception", lambda e: heard.append(e.kind))
        target.subscribe("*", lambda e: heard.append("all"))

        delivered = target.replay(log.snapshot())

        self.assertEqual(delivered, 2)
        self.assertEqual(heard, ["perception", "all", "all"])
        self.assertEqual(target.history, [], "replay must not invent history")
        self.assertEqual(target.publish("next").sequence, 1, "replay must not consume sequence")

    def test_a_replayed_handler_failure_is_recorded_and_replay_continues(self):
        events = [Event(kind="a"), Event(kind="b")]

        def boom(event: Event) -> None:
            raise RuntimeError("nope")

        bus = EventBus()
        bus.subscribe("a", boom)
        seen: list[str] = []
        bus.subscribe("b", lambda e: seen.append(e.kind))

        self.assertEqual(bus.replay(events), 2)
        self.assertEqual(seen, ["b"])
        self.assertEqual(len(bus.errors), 1)


if __name__ == "__main__":
    unittest.main()
