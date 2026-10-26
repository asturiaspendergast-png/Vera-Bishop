"""Perception — scent.

Scent does not localize; it lingers. So this organ drops the spatial step and
spends its attention budget on concentration and persistence instead. A smell
that was present last tick but weaker now is *fading*, and fading is what the
memory branch uses to close a trail.
"""
from __future__ import annotations

from typing import Any

from ...bark.contracts import Percept, SenseName
from .organ import SenseOrgan


class ScentOrgan(SenseOrgan):
    sense = SenseName.SCENT
    BASE_WEIGHT = 0.85  # slow, ambient, low urgency
    MAX_PERCEPTS = 3

    def __init__(self, port, *, name: str | None = None) -> None:
        super().__init__(port, name=name)
        self._previous: dict[str, float] = {}

    def _transduce(self, raw: dict[str, Any]) -> list[dict[str, Any]]:
        humidity = float(raw.get("humidity", 0.5))
        scents = raw.get("scents", {})
        if isinstance(scents, dict):
            pairs = scents.items()
        else:
            pairs = ((s.get("label", "scent"), s.get("concentration", 0.3)) for s in scents)
        return [
            {"label": str(label), "concentration": float(conc), "humidity": humidity}
            for label, conc in pairs
        ]

    def _normalize(self, signal: dict[str, Any]) -> dict[str, float]:
        concentration = self._clamp(signal["concentration"])
        previous = self._previous.get(signal["label"], concentration)
        trend = self._clamp((concentration - previous + 1.0) / 2.0)
        return {
            "concentration": concentration,
            # Humidity carries odour; dry air flattens it.
            "carry": self._clamp(0.4 + 0.6 * self._clamp(signal["humidity"])),
            "trend": trend,
        }

    def _attend(self, signal: dict[str, Any], features: dict[str, float]) -> float:
        raw = 0.6 * features["concentration"] * features["carry"] + 0.4 * abs(features["trend"] - 0.5) * 2
        return self._clamp(self.BASE_WEIGHT * raw)

    def _encode(self, signal, features, salience, *, seen) -> Percept | None:
        label = signal["label"]
        self._previous[label] = features["concentration"]
        return Percept(
            sense=self.sense,
            label=label,
            features=features,
            salience=salience,
            confidence=self._clamp(0.4 + 0.4 * features["concentration"]),
            novelty=self._novelty(label, seen),
        )
