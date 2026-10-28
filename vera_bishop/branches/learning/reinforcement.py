"""Learning — reinforcement from prediction error.

Vera predicts what her action will achieve. This branch compares the
prediction with the outcome and changes exactly one thing: the estimated
reliability of *that kind of action in that situation*. It does not rewrite
memory and it does not touch personality traits.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

SAVE_NAME = "reinforcement.json"
FORMAT_VERSION = 1


@dataclass
class Reinforcement:
    #: key = "action@context", value = reliability estimate in 0..1
    reliability: dict[str, float] = field(default_factory=dict)
    history: list[dict] = field(default_factory=list)
    learning_rate: float = 0.25
    floor: float = 0.05
    ceiling: float = 0.95
    #: Where the lesson lives between processes. Not part of the estimate, so
    #: it is excluded from ``to_dict`` and from equality.
    path: str | None = field(default=None, repr=False, compare=False)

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

    # ------------------------------------------------------------ persistence
    def snapshot(self) -> dict[str, Any]:
        """The whole lesson, in a deterministic order.

        Reliability is the state; history is the evidence for it. Both survive
        a restart, because a lesson with no account of how it was learned is
        indistinguishable from a preference.
        """
        return {
            "version": FORMAT_VERSION,
            "learning_rate": self.learning_rate,
            "floor": self.floor,
            "ceiling": self.ceiling,
            "reliability": {key: round(self.reliability[key], 6)
                            for key in sorted(self.reliability)},
            "history": self.history[-50:],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, path: str | None = None) -> "Reinforcement":
        if int(data.get("version", 0)) != FORMAT_VERSION:
            raise ValueError(f"unsupported reinforcement format {data.get('version')!r}")
        store = cls(
            reliability={str(k): float(v) for k, v in data.get("reliability", {}).items()},
            history=list(data.get("history", []))[-500:],
            learning_rate=float(data.get("learning_rate", 0.25)),
            floor=float(data.get("floor", 0.05)),
            ceiling=float(data.get("ceiling", 0.95)),
            path=path,
        )
        return store

    def save(self, path: str | Path | None = None) -> Path | None:
        target = Path(path) if path else (Path(self.path) if self.path else None)
        if target is None:
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.snapshot(), indent=1, sort_keys=True, ensure_ascii=False)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(payload, encoding="utf-8")
        os.replace(temporary, target)
        return target

    @classmethod
    def open(cls, home: str | Path | None = None, **kwargs: Any) -> "Reinforcement":
        """Load the lesson from ``home`` if there is one, otherwise start neutral."""
        if home is None:
            return cls(**kwargs)
        path = Path(home) / SAVE_NAME
        if not path.is_file():
            return cls(path=str(path), **kwargs)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data, path=str(path))
