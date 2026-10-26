"""Learning — reinforcement from prediction error.

Vera predicts what her action will achieve. This branch compares the
prediction with the outcome and changes exactly one thing: the estimated
reliability of *that kind of action in that situation*. It does not rewrite
memory and it does not touch personality traits.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Reinforcement:
    #: key = "action@context", value = reliability estimate in 0..1
    reliability: dict[str, float] = field(default_factory=dict)
    history: list[dict] = field(default_factory=list)
    learning_rate: float = 0.25
    floor: float = 0.05
    ceiling: float = 0.95

    @staticmethod
    def key(action: str, context: str) -> str:
        return f"{action}@{context}"

    def estimate(self, action: str, context: str, default: float = 0.5) -> float:
        return self.reliability.get(self.key(action, context), default)

    def observe(self, action: str, context: str, predicted: float, actual: float) -> dict:
        key = self.key(action, context)
        previous = self.reliability.get(key, 0.5)
        error = float(actual) - float(predicted)
        updated = previous + self.learning_rate * error
        updated = max(self.floor, min(self.ceiling, updated))
        self.reliability[key] = updated
        record = {
            "action": action,
            "context": context,
            "predicted": round(float(predicted), 4),
            "actual": round(float(actual), 4),
            "error": round(error, 4),
            "reliability": round(updated, 4),
        }
        self.history.append(record)
        if len(self.history) > 500:
            self.history = self.history[-500:]
        return record

    def best_action(self, candidates: list[tuple[str, str]]) -> tuple[str, str, float] | None:
        scored = [(a, c, self.estimate(a, c)) for a, c in candidates]
        if not scored:
            return None
        return max(scored, key=lambda item: item[2])

    def to_dict(self) -> dict:
        return {"reliability": dict(self.reliability), "history": self.history[-50:]}
