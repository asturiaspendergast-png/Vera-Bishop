"""Perception — taste.

Taste is the only organ that must be *invited*: nothing reaches it unless
something is in her mouth. Its transduction therefore returns nothing at all
unless a substance is explicitly present, and its encode step classifies the
substance rather than merely labelling it.
"""
from __future__ import annotations

from typing import Any

from ...bark.contracts import Percept, SenseName
from .organ import SenseOrgan


TASTE_AXES = ("sweet", "sour", "salty", "bitter", "umami")


class TasteOrgan(SenseOrgan):
    sense = SenseName.TASTE
    BASE_WEIGHT = 1.5  # the most direct, least deniable sense
    MAX_PERCEPTS = 2

    def _transduce(self, raw: dict[str, Any]) -> list[dict[str, Any]]:
        return [
            {
                "label": str(s.get("label", "substance")),
                "axes": {axis: float(s.get(axis, 0.0)) for axis in TASTE_AXES},
                "temperature": float(s.get("temperature", 0.5)),
                "x": s.get("x"),
                "y": s.get("y"),
            }
            for s in raw.get("substances", ())
        ]

    def _normalize(self, signal: dict[str, Any]) -> dict[str, float]:
        axes = {axis: self._clamp(signal["axes"][axis]) for axis in TASTE_AXES}
        features = dict(axes)
        features["intensity"] = self._clamp(sum(axes.values()) / len(TASTE_AXES) * 2.0)
        features["warmth"] = self._clamp(signal["temperature"])
        return features

    def _attend(self, signal: dict[str, Any], features: dict[str, float]) -> float:
        return self._clamp(self.BASE_WEIGHT * (0.6 * features["intensity"] + 0.4 * features["warmth"]))

    def _encode(self, signal, features, salience, *, seen) -> Percept | None:
        dominant_axis = max(TASTE_AXES, key=lambda a: features[a])
        label = f"{dominant_axis}:{signal['label']}"
        return Percept(
            sense=self.sense,
            label=label,
            features=features,
            salience=salience,
            confidence=self._clamp(0.7 + 0.3 * features["intensity"]),
            novelty=self._novelty(label, seen),
            # A taste is of something somewhere, so it carries the cup's point
            # when the world supplies one. It is still optional: a bare port
            # that reports chemistry without coordinates stays spatial-free.
            spatial=((signal["x"], signal["y"])
                     if signal.get("x") is not None else None),
        )
