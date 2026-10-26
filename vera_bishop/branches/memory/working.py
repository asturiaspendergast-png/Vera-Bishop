"""Memory — bounded working memory.

Working memory is what she can hold in mind at once. It is a deque with a cap,
and eviction is explicit: an evicted item is not deleted, it is *consolidated*
by the trunk loop, which writes it to the codex before dropping the handle.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Iterable


@dataclass
class WorkingItem:
    key: str
    value: Any
    weight: float = 1.0
    tick: int = 0


class WorkingMemory:
    def __init__(self, capacity: int = 12) -> None:
        self.capacity = capacity
        self._items: deque[WorkingItem] = deque()
        self.evicted: list[WorkingItem] = []

    def __len__(self) -> int:
        return len(self._items)

    def hold(self, key: str, value: Any, *, weight: float = 1.0, tick: int = 0) -> None:
        for item in list(self._items):
            if item.key == key:
                self._items.remove(item)
        self._items.append(WorkingItem(key=key, value=value, weight=weight, tick=tick))
        self._trim()

    def _trim(self) -> None:
        while len(self._items) > self.capacity:
            # Drop the lowest weight, breaking ties with the oldest.
            victim = min(self._items, key=lambda i: (i.weight, i.tick))
            self._items.remove(victim)
            self.evicted.append(victim)
            if len(self.evicted) > self.capacity * 4:
                self.evicted = self.evicted[-self.capacity * 2:]

    def drain_evicted(self) -> list[WorkingItem]:
        out = list(self.evicted)
        self.evicted.clear()
        return out

    def keys(self) -> list[str]:
        return [item.key for item in self._items]

    def top(self, n: int = 3) -> list[WorkingItem]:
        return sorted(self._items, key=lambda i: i.weight, reverse=True)[:n]

    def snapshot(self) -> list[dict]:
        return [{"key": i.key, "weight": i.weight, "tick": i.tick} for i in self._items]


@dataclass
class ConsolidationLog:
    """What was written to the codex, in order. Bounded so it cannot grow forever."""

    entries: list[dict] = field(default_factory=list)
    cap: int = 200

    def add(self, entry: dict) -> None:
        self.entries.append(entry)
        if len(self.entries) > self.cap:
            self.entries = self.entries[-self.cap:]
