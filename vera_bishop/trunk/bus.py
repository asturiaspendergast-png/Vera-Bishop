"""Trunk — the event bus.

Small and synchronous on purpose: a cognitive tick must be orderable and
replayable. Async subscribers would make a tick's effects racy, and the whole
point of the loop is that one tick has one deterministic outcome.
"""
from __future__ import annotations

import json
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping


@dataclass
class Event:
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)
    source: str = "trunk"
    timestamp: float = field(default_factory=time.time)
    sequence: int = 0

    def to_dict(self) -> dict[str, Any]:
        """The event as plain data, for a log file or a bridge frame."""
        return {
            "kind": self.kind,
            "payload": dict(self.payload),
            "source": self.source,
            "timestamp": self.timestamp,
            "sequence": self.sequence,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Event":
        """Inverse of :meth:`to_dict`. Unknown fields are ignored."""
        return cls(
            kind=str(data["kind"]),
            payload=dict(data.get("payload") or {}),
            source=str(data.get("source", "trunk")),
            timestamp=float(data.get("timestamp", 0.0)),
            sequence=int(data.get("sequence", 0)),
        )


class EventBus:
    def __init__(self, *, history: int = 500) -> None:
        self._subscribers: dict[str, list[Callable[[Event], None]]] = defaultdict(list)
        self._sequence = 0
        self.history: list[Event] = []
        self.history_cap = history
        self.errors: list[str] = []

    def subscribe(self, kind: str, handler: Callable[[Event], None]) -> None:
        self._subscribers[kind].append(handler)

    def publish(self, kind: str, payload: dict[str, Any] | None = None, *, source: str = "trunk") -> Event:
        self._sequence += 1
        event = Event(kind=kind, payload=payload or {}, source=source, sequence=self._sequence)
        self.history.append(event)
        if len(self.history) > self.history_cap:
            self.history = self.history[-self.history_cap:]
        for handler in list(self._subscribers.get(kind, ())) + list(self._subscribers.get("*", ())):
            try:
                handler(event)
            except Exception as exc:  # telemetry must never mask a tick
                self.errors.append(f"{kind}: {type(exc).__name__}: {exc}")
        return event

    def kinds(self) -> dict[str, int]:
        counts: dict[str, int] = defaultdict(int)
        for event in self.history:
            counts[event.kind] += 1
        return dict(counts)

    def unsubscribe(self, kind: str, handler: Callable[[Event], None]) -> bool:
        """Remove one handler. Returns whether it was there to remove.

        ``subscribe`` had no inverse, so a long session could only accumulate
        handlers. That is a leak the type system cannot see.
        """
        handlers = self._subscribers.get(kind)
        if not handlers or handler not in handlers:
            return False
        handlers.remove(handler)
        if not handlers:
            self._subscribers.pop(kind, None)
        return True

    def subscriber_count(self, kind: str | None = None) -> int:
        """How many handlers are attached, for one kind or all of them."""
        if kind is not None:
            return len(self._subscribers.get(kind, ()))
        return sum(len(group) for group in self._subscribers.values())

    def replay(self, events: Iterable[Event]) -> int:
        """Deliver recorded events to current subscribers without re-sequencing.

        Only *delivery* is replayed. No history is appended and no sequence
        number is consumed, so a replay can never make the live history
        disagree with the tick that produced it.

        A handler that raises is recorded in :attr:`errors` and the replay
        continues, exactly as :meth:`publish` behaves. Note that a recorder
        attached to ``"*"`` will capture the replayed events again.
        """
        delivered = 0
        for event in events:
            handlers = list(self._subscribers.get(event.kind, ())) + list(
                self._subscribers.get("*", ())
            )
            for handler in handlers:
                try:
                    handler(event)
                except Exception as exc:  # a replay must not stop at one bad handler
                    self.errors.append(
                        f"replay {event.kind}: {type(exc).__name__}: {exc}"
                    )
            delivered += 1
        return delivered


class EventLog:
    """An append-only record of the events a tick published, as JSON lines.

    The archive carried an in-memory ``EventRecorder`` and a ``EventReplay``
    that serialised ``__dict__``; a replay of that file could not be loaded back
    into a typed event. This keeps the recorder's shape and writes one JSON
    object per line, so a truncated final line costs one event rather than the
    whole log.

    Attach it to a bus with :meth:`attach`; ``"*"`` sees every kind exactly
    once, because :meth:`EventBus.publish` delivers to a kind's handlers and to
    the wildcard's, never to the same list twice.
    """

    def __init__(self) -> None:
        self.events: list[Event] = []

    def handler(self, event: Event) -> None:
        self.events.append(event)

    def attach(self, bus: EventBus) -> "EventLog":
        bus.subscribe("*", self.handler)
        return self

    def clear(self) -> None:
        self.events.clear()

    def snapshot(self) -> tuple[Event, ...]:
        return tuple(self.events)

    def to_dicts(self) -> list[dict[str, Any]]:
        return [event.to_dict() for event in self.events]

    def save(self, path: str | Path) -> int:
        """Write the log by rename, so a reader never sees half a line count."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            json.dumps(event.to_dict(), sort_keys=True, ensure_ascii=False)
            for event in self.events
        ]
        text = "\n".join(lines) + ("\n" if lines else "")
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(target)
        return len(lines)

    @staticmethod
    def load(path: str | Path) -> list[Event]:
        """Read a log back into events. Blank lines are skipped, order kept."""
        text = Path(path).read_text(encoding="utf-8")
        return [Event.from_dict(json.loads(line)) for line in text.splitlines() if line.strip()]
