"""Cognition — attention.

Attention is a bounded resource, not a filter that passes everything at a
lower volume (Law L5). What is not selected here is not forgotten — it still
went into the codex — but it does not reach the executive, so it cannot cause
an action.

Two things move a percept up this list: how it looks now (salience, threat,
novelty, energy) and what she was already thinking about, read from the thought
lattice's residual activation. The second is deliberately the weaker signal and
hard-capped at ``residual_gain`` (25% by default), so a held concept can be
outranked by anything clearly more salient. Without the cap, a lattice that was
seeded once would lock attention onto one label and starve the other senses —
the exact failure Law L5 exists to prevent.
"""
from __future__ import annotations

from typing import Iterable

from ...bark.contracts import Percept

#: Labels that get extra pull when she is already alarmed.
THREAT_MARKERS = (
    "sharp", "edge", "fire", "smoke", "growl", "shout", "scream", "crash",
    "cold", "dark", "fall", "hit", "break", "alarm", "danger",
)


class Attention:
    def __init__(
        self,
        *,
        capacity: int = 6,
        threat_gain: float = 1.6,
        novelty_gain: float = 1.35,
        floor: float = 0.12,
        residual_gain: float = 0.25,
        residual_floor: float = 0.5,
    ) -> None:
        self.capacity = capacity
        self.threat_gain = threat_gain
        self.novelty_gain = novelty_gain
        self.floor = floor
        #: Hard ceiling on the lattice's influence. Never above 50% even if a
        #: caller asks for more; the point is a tilt, not a veto.
        self.residual_gain = max(0.0, min(0.5, float(residual_gain)))
        #: Below this, the field is too faint to be said to be "on her mind" and
        #: is ignored entirely, which is what lets an unreinforced thought stop
        #: influencing instead of lingering as a permanent whisper.
        self.residual_floor = max(1e-6, float(residual_floor))
        self.last_rejected: list[str] = []
        #: Gains actually applied to the percepts in the last selection.
        self.last_residual_gains: dict[str, float] = {}

    def _gain(self, percept: Percept, affect: dict[str, float]) -> float:
        gain = 1.0
        anxious = affect.get("threat", 0.0)
        curious = affect.get("curiosity", 0.5)
        if any(marker in percept.label.lower() for marker in THREAT_MARKERS):
            gain *= 1.0 + (self.threat_gain - 1.0) * anxious
        gain *= 1.0 + (self.novelty_gain - 1.0) * percept.novelty * curious
        if affect.get("energy", 1.0) < 0.25:
            gain *= 0.7
        return gain

    def residual_gains(self, residual: dict[str, float] | None) -> dict[str, float]:
        """Turn a lattice snapshot into per-label multipliers, bounded.

        Two factors, and both matter:

        * **relative** — every concept is scaled against the strongest one, so
          the field differentiates instead of awarding the full 25% to anything
          above a fixed weight (the first version did that, and after three ticks
          every attended label was at 1.25×, which is a no-op);
        * **absolute gate** — if the strongest concept is below ``residual_floor``
          the field is ignored entirely, so a faded thought really stops
          influencing rather than whispering forever.
        """
        weights = {label: max(0.0, float(weight))
                   for label, weight in (residual or {}).items() if float(weight) > 0.0}
        if not weights:
            return {}
        top = max(weights.values())
        if top < self.residual_floor:
            return {}
        gate = min(1.0, top / self.residual_floor)
        gains: dict[str, float] = {}
        for label, weight in weights.items():
            strength = (weight / top) * gate
            gain = 1.0 + self.residual_gain * strength
            if gain > 1.0005:
                gains[label] = round(gain, 4)
        return gains

    def select(self, percepts: Iterable[Percept], affect: dict[str, float] | None = None,
               residual: dict[str, float] | None = None) -> list[Percept]:
        affect = affect or {}
        percepts = list(percepts)
        gains = self.residual_gains(residual)
        applied: dict[str, float] = {}
        scored = []
        for percept in percepts:
            gain = gains.get(percept.label, 1.0)
            if gain > 1.0:
                applied[percept.label] = gain
            score = percept.salience * self._gain(percept, affect) * gain
            if score >= self.floor:
                scored.append((score, percept))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        chosen = [p for _, p in scored[: self.capacity]]
        self.last_rejected = [p.label for _, p in scored[self.capacity:]]
        self.last_residual_gains = applied
        return chosen
