"""Perception — sight.

Transduction is luminance and colour; normalization separates brightness from
contrast, because a bright flat wall should not out-shout a dim moving edge.
Sight is the only organ that carries a spatial coordinate into the percept, so
it is what gives the avatar somewhere to look.
"""
from __future__ import annotations

from typing import Any

from ...bark.contracts import Percept, SenseName
from .organ import SenseOrgan


class SightOrgan(SenseOrgan):
    sense = SenseName.SIGHT
    BASE_WEIGHT = 1.15
    MAX_PERCEPTS = 5

    def _transduce(self, raw: dict[str, Any]) -> list[dict[str, Any]]:
        ambient = float(raw.get("ambient_light", 0.6))
        signals = []
        for obj in raw.get("objects", ()):
            signals.append(
                {
                    "label": str(obj.get("label", "object")),
                    "x": obj.get("x"),
                    "y": obj.get("y"),
                    "brightness": float(obj.get("brightness", ambient)),
                    "saturation": float(obj.get("saturation", 0.5)),
                    "contrast": float(obj.get("contrast", 0.5)),
                    "ambient": ambient,
                }
            )
        return signals

    def _normalize(self, signal: dict[str, Any]) -> dict[str, float]:
        ambient = self._clamp(signal["ambient"])
        brightness = self._clamp(signal["brightness"])
        # Luminance is relative to the room, so a candle in a dark room reads high.
        luminance = self._clamp(brightness / max(0.05, ambient))
        return {
            "luminance": luminance,
            "contrast": self._clamp(signal["contrast"]),
            "saturation": self._clamp(signal["saturation"]),
            "proximity": self._proximity(signal.get("x"), signal.get("y"), None),
        }

    def _attend(self, signal: dict[str, Any], features: dict[str, float]) -> float:
        # Contrast dominates: edges and differences are what eyes are for.
        raw = 0.45 * features["contrast"] + 0.3 * features["luminance"] + 0.25 * features["saturation"]
        return self._clamp(self.BASE_WEIGHT * raw)

    def _encode(self, signal, features, salience, *, seen) -> Percept | None:
        label = signal["label"]
        novelty = self._novelty(label, seen)
        return Percept(
            sense=self.sense,
            label=label,
            features=features,
            salience=salience,
            confidence=self._clamp(0.55 + 0.4 * features["contrast"]),
            novelty=novelty,
            spatial=(signal["x"], signal["y"]) if signal.get("x") is not None else None,
        )
