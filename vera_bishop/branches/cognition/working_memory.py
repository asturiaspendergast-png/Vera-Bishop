"""Cognition — bounded, tick-clocked working memory (module 079).

The recovered 079 used ``time.time()`` in two places, which makes its eviction
order depend on wall-clock timing and therefore not replayable. This version
keeps the same activation formula but measures age in **ticks** supplied by the
caller. No clock is read here.

Working memory is deliberately small: seven slots by default. Eviction is
visible (the item is returned by the trim operation? no — the caller can
snapshot before noting) and never silently deletes from the long-term store;
this module only decides what stays in mind right now.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

VERSION = 1


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


@dataclass
class WorkingItem:
    label: str
    salience: float = 1.0
    relevance: float = 0.5
    emotional_weight: float = 0.0
    source: str | None = None
    created_at: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.label, str) or not self.label.strip():
            raise ValueError("label must be a non-empty string")
        self.label = self.label.strip()
        self.salience = _clamp(self.salience)
        self.relevance = _clamp(self.relevance)
        self.emotional_weight = _clamp(self.emotional_weight)
        self.created_at = float(self.created_at)
        if self.source is not None:
            self.source = str(self.source)

    def activation(self, now: float | None = None) -> float:
        """Recency-weighted activation; ``now`` is a tick, not a clock."""
        reference = self.created_at if now is None else float(now)
        age = max(0.0, reference - self.created_at)
        recency = 1.0 / (1.0 + age)
        return _clamp(
            self.salience * (0.5 + self.relevance)
            * (1.0 + self.emotional_weight) * recency,
            0.0, 4.0,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "salience": self.salience,
            "relevance": self.relevance,
            "emotional_weight": self.emotional_weight,
            "source": self.source,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "WorkingItem":
        return cls(
            label=data["label"],
            salience=float(data.get("salience", 1.0)),
            relevance=float(data.get("relevance", 0.5)),
            emotional_weight=float(data.get("emotional_weight", 0.0)),
            source=data.get("source"),
            created_at=float(data.get("created_at", 0.0)),
        )


class BoundedWorkingMemory:
    """A fixed-capacity set of the items currently most active."""

    def __init__(self, capacity: int = 7) -> None:
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        self.capacity = int(capacity)
        self.items: list[WorkingItem] = []

    def note(self, item: WorkingItem, *, now: float | None = None) -> list[WorkingItem]:
        """Insert or refresh an item; returns any items evicted by the trim.

        A repeated label replaces the old item, so repeatedly noticing the same
        thing does not fill the buffer with duplicates.
        """
        if not isinstance(item, WorkingItem):
            raise TypeError("item must be a WorkingItem")
        self.items = [existing for existing in self.items if existing.label != item.label]
        self.items.append(item)
        return self._trim(now)

    def _trim(self, now: float | None = None) -> list[WorkingItem]:
        reference = now
        if reference is None and self.items:
            reference = max(item.created_at for item in self.items)
        evicted: list[WorkingItem] = []
        while len(self.items) > self.capacity:
            weakest = min(self.items, key=lambda item: item.activation(reference))
            self.items.remove(weakest)
            evicted.append(weakest)
        return evicted

    def top(self, n: int = 5, *, now: float | None = None) -> list[WorkingItem]:
        reference = now
        if reference is None and self.items:
            reference = max(item.created_at for item in self.items)
        return sorted(self.items, key=lambda item: item.activation(reference),
                      reverse=True)[:max(0, int(n))]

    def snapshot(self, *, now: float | None = None) -> list[dict[str, Any]]:
        return [
            {**item.to_dict(), "activation": item.activation(now)}
            for item in self.top(len(self.items), now=now)
        ]

    def clear(self) -> None:
        self.items.clear()

    def __len__(self) -> int:
        return len(self.items)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": VERSION,
            "capacity": self.capacity,
            "items": [item.to_dict() for item in self.items],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "BoundedWorkingMemory":
        if int(data.get("version", VERSION)) != VERSION:
            raise ValueError("unsupported working memory version")
        memory = cls(capacity=int(data.get("capacity", 7)))
        memory.items = [WorkingItem.from_dict(item) for item in data.get("items", [])]
        memory._trim()
        return memory
