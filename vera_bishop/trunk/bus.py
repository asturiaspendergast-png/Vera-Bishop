"""Trunk — the event bus.

Small and synchronous on purpose: a cognitive tick must be orderable and
replayable. Async subscribers would make a tick's effects racy, and the whole
point of the loop is that one tick has one deterministic outcome.
"""
from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Event:
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)
    source: str = "trunk"
    timestamp: float = field(default_factory=time.time)
    sequence: int = 0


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
