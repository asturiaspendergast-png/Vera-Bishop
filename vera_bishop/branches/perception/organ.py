"""Branch: perception — the sense organ.

Every one of the Big Five is the *same* organ running the same four phases:

    transduce -> normalize -> attend -> encode

The organs differ only in what those phases mean for their modality. This is
why the five read as siblings in the source tree: five small files, one shared
body. Sight weights spatial extent; hearing weights onset; touch weights
contact pressure; scent weights persistence; taste weights chemistry. The
pipeline never changes, only the numbers inside it.
"""
from __future__ import annotations

from typing import Any, Iterable

from ...bark.contracts import Percept, Phase, SenseName
from ...bark.ports import SensePort


class SenseOrgan:
    """Base class for a single sense.

    Subclasses override the four phase hooks. They must not override
    ``perceive``: the phase order and the trace are the contract (Law L1).
    """

    sense: SenseName = SenseName.SIGHT

    #: Relative pull this modality has on attention when everything else is equal.
    BASE_WEIGHT: float = 1.0
    #: Hard cap on how many percepts this organ may emit per tick (Law L5).
    MAX_PERCEPTS: int = 4
    #: Salience below which a percept is dropped rather than encoded.
    ATTENTION_FLOOR: float = 0.08

    def __init__(self, port: SensePort, *, name: str | None = None) -> None:
        self.port = port
        self.name = name or f"{self.sense.value}_organ"
        self.last_trace: tuple[str, ...] = ()

    # ---------------------------------------------------------------- phases
    def _transduce(self, raw: dict[str, Any]) -> list[dict[str, Any]]:
        """Raw modality data -> candidate signals. No meaning yet."""
        raise NotImplementedError

    def _normalize(self, signal: dict[str, Any]) -> dict[str, float]:
        """Candidate signal -> bounded 0..1 feature vector."""
        raise NotImplementedError

    def _attend(self, signal: dict[str, Any], features: dict[str, float]) -> float:
        """Features -> salience. The only place attention is decided."""
        raise NotImplementedError

    def _encode(
        self,
        signal: dict[str, Any],
        features: dict[str, float],
        salience: float,
        *,
        seen: set[str] | None,
    ) -> Percept | None:
        """Features + salience -> a Percept, or None if not worth encoding."""
        raise NotImplementedError

    # ------------------------------------------------------------- pipeline
    def perceive(self, *, seen: set[str] | None = None) -> list[Percept]:
        """Run the four phases in order and return encoded percepts."""
        raw = self.port.sample() or {}
        trace: list[str] = [Phase.TRANSDUCE.value]
        signals = self._transduce(raw)

        trace.append(Phase.NORMALIZE.value)
        scored: list[tuple[dict[str, Any], dict[str, float], float]] = []
        for signal in signals:
            features = self._normalize(signal)
            scored.append((signal, features, 0.0))

        trace.append(Phase.ATTEND.value)
        attended: list[tuple[dict[str, Any], dict[str, float], float]] = []
        for signal, features, _ in scored:
            salience = self._attend(signal, features)
            if salience >= self.ATTENTION_FLOOR:
                attended.append((signal, features, salience))

        attended.sort(key=lambda item: item[2], reverse=True)
        attended = attended[: self.MAX_PERCEPTS]

        trace.append(Phase.ENCODE.value)
        percepts: list[Percept] = []
        for signal, features, salience in attended:
            percept = self._encode(signal, features, salience, seen=seen)
            if percept is not None:
                percepts.append(
                    Percept(
                        sense=percept.sense,
                        label=percept.label,
                        features=percept.features,
                        salience=percept.salience,
                        confidence=percept.confidence,
                        novelty=percept.novelty,
                        spatial=percept.spatial,
                        timestamp=percept.timestamp,
                        percept_id=percept.percept_id,
                        # An organ may declare its own (longer) trace; the base
                        # trace is the fallback, never an overwrite.
                        phase_trace=percept.phase_trace or tuple(trace),
                    ).clamped()
                )

        self.last_trace = tuple(trace)
        return percepts

    # ---------------------------------------------------------------- utils
    @staticmethod
    def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
        return max(low, min(high, float(value)))

    def _novelty(self, label: str, seen: set[str] | None) -> float:
        if seen is None:
            return 0.5
        return 0.0 if label in seen else 1.0

    def _proximity(self, x: float | None, y: float | None, body: tuple[float, float] | None) -> float:
        """1.0 at zero distance, falling off to 0.0 by 10 world units."""
        if x is None or y is None or body is None:
            return 0.5
        dist = ((x - body[0]) ** 2 + (y - body[1]) ** 2) ** 0.5
        return self._clamp(1.0 - dist / 10.0)


def summarise(percepts: Iterable[Percept]) -> str:
    percepts = list(percepts)
    if not percepts:
        return "nothing"
    return ", ".join(f"{p.label}({p.salience:.2f})" for p in percepts)
