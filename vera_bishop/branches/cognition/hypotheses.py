"""Cognition — competing hypotheses (module 073).

The recovered 073 could build a list and sort it. It had no way to add a
hypothesis, no way to support or contradict one, no bound, and no persistence.
This completes those mechanics.

Confidence is a belief, not a probability estimate: support raises it toward
1.0, contradiction lowers it toward 0.0, and the arithmetic is deliberately
simple enough to audit. A hypothesis is never silently deleted by evidence; it
falls in rank, and an explicit ``prune`` is the only removal.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

VERSION = 1


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _statement(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("statement must be a non-empty string")
    return value.strip()


@dataclass
class Hypothesis:
    statement: str
    confidence: float = 0.5
    evidence: list[str] = field(default_factory=list)
    alternatives: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.statement = _statement(self.statement)
        self.confidence = _clamp(self.confidence)
        self.evidence = list(dict.fromkeys(str(e) for e in self.evidence if str(e)))
        self.alternatives = list(dict.fromkeys(
            _statement(a) for a in self.alternatives
        ))

    def support(self, evidence: str, *, weight: float = 0.5) -> None:
        weight = _clamp(weight)
        note = str(evidence).strip()
        if note and note not in self.evidence:
            self.evidence.append(note)
        # Noisy-OR toward 1.0: repeated weak support has diminishing returns.
        self.confidence = _clamp(1.0 - (1.0 - self.confidence) * (1.0 - weight))

    def contradict(self, evidence: str, *, weight: float = 0.5) -> None:
        weight = _clamp(weight)
        note = str(evidence).strip()
        if note and note not in self.evidence:
            self.evidence.append(note)
        self.confidence = _clamp(self.confidence * (1.0 - weight))

    def to_dict(self) -> dict[str, Any]:
        return {
            "statement": self.statement,
            "confidence": self.confidence,
            "evidence": list(self.evidence),
            "alternatives": list(self.alternatives),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Hypothesis":
        return cls(
            statement=data["statement"],
            confidence=float(data.get("confidence", 0.5)),
            evidence=list(data.get("evidence", [])),
            alternatives=list(data.get("alternatives", [])),
        )


class HypothesisSet:
    """A bounded, ranked set of explanations for the same observation."""

    def __init__(self, *, max_items: int = 32) -> None:
        if max_items < 1:
            raise ValueError("max_items must be >= 1")
        self.max_items = int(max_items)
        self.items: list[Hypothesis] = []

    def add(
        self,
        statement: str,
        *,
        confidence: float = 0.5,
        evidence: Iterable[str] = (),
        alternatives: Iterable[str] = (),
    ) -> Hypothesis:
        statement = _statement(statement)
        existing = self.get(statement)
        if existing is not None:
            existing.confidence = _clamp(confidence)
            for note in evidence:
                if str(note) and str(note) not in existing.evidence:
                    existing.evidence.append(str(note))
            existing.alternatives = list(dict.fromkeys(
                list(existing.alternatives) + [_statement(a) for a in alternatives]
            ))
            return existing
        hypothesis = Hypothesis(
            statement=statement,
            confidence=confidence,
            evidence=list(evidence),
            alternatives=list(alternatives),
        )
        self.items.append(hypothesis)
        self._enforce_capacity()
        return hypothesis

    def get(self, statement: str) -> Hypothesis | None:
        statement = statement.strip() if isinstance(statement, str) else statement
        for item in self.items:
            if item.statement == statement:
                return item
        return None

    def support(self, statement: str, evidence: str, *, weight: float = 0.5) -> Hypothesis:
        hypothesis = self.get(statement) or self.add(statement)
        hypothesis.support(evidence, weight=weight)
        return hypothesis

    def contradict(self, statement: str, evidence: str, *, weight: float = 0.5) -> Hypothesis:
        hypothesis = self.get(statement) or self.add(statement)
        hypothesis.contradict(evidence, weight=weight)
        return hypothesis

    def rank(self) -> list[Hypothesis]:
        return sorted(self.items, key=lambda h: (-h.confidence, h.statement))

    def best(self) -> Hypothesis | None:
        ranked = self.rank()
        return ranked[0] if ranked else None

    def prune(self, *, minimum_confidence: float = 0.05,
              keep: int | None = None) -> list[Hypothesis]:
        """Explicitly drop weak hypotheses; returns what was removed."""
        floor = _clamp(minimum_confidence)
        removed = [h for h in self.items if h.confidence < floor]
        self.items = [h for h in self.items if h.confidence >= floor]
        limit = self.max_items if keep is None else max(0, int(keep))
        if len(self.items) > limit:
            keepers = set(h.statement for h in self.rank()[:limit])
            removed.extend(h for h in self.items if h.statement not in keepers)
            self.items = [h for h in self.items if h.statement in keepers]
        return removed

    def _enforce_capacity(self) -> None:
        if len(self.items) > self.max_items:
            keepers = set(h.statement for h in self.rank()[:self.max_items])
            self.items = [h for h in self.items if h.statement in keepers]

    def __len__(self) -> int:
        return len(self.items)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": VERSION,
            "max_items": self.max_items,
            "items": [h.to_dict() for h in self.items],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "HypothesisSet":
        if int(data.get("version", VERSION)) != VERSION:
            raise ValueError("unsupported hypothesis set version")
        hypotheses = cls(max_items=int(data.get("max_items", 32)))
        hypotheses.items = [Hypothesis.from_dict(item) for item in data.get("items", [])]
        hypotheses._enforce_capacity()
        return hypotheses
