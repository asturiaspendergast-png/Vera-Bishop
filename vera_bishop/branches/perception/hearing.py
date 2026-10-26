"""Perception — hearing.

Hearing is the only organ whose transduction is inherently temporal: a sound
exists because it started. Normalization therefore includes onset, and a
voice is separated from an environmental sound before encoding, because it is
the signal that routes to speech rather than to navigation.
"""
from __future__ import annotations

from typing import Any

from ...bark.contracts import Percept, SenseName
from .organ import SenseOrgan


class HearingOrgan(SenseOrgan):
    sense = SenseName.HEARING
    BASE_WEIGHT = 1.25
    MAX_PERCEPTS = 4

    def _transduce(self, raw: dict[str, Any]) -> list[dict[str, Any]]:
        signals = []
        for sound in raw.get("sounds", ()):
            signals.append(
                {
                    "label": str(sound.get("label", "sound")),
                    "loudness": float(sound.get("loudness", 0.4)),
                    "onset": float(sound.get("onset", 0.5)),
                    "voice": bool(sound.get("voice", False)),
                    "speaker": sound.get("speaker"),
                    "x": sound.get("x"),
                    "y": sound.get("y"),
                    "text": sound.get("text", ""),
                }
            )
        return signals

    def _normalize(self, signal: dict[str, Any]) -> dict[str, float]:
        return {
            "loudness": self._clamp(signal["loudness"]),
            "onset": self._clamp(signal["onset"]),
            "proximity": self._proximity(signal.get("x"), signal.get("y"), None),
            "is_voice": 1.0 if signal["voice"] else 0.0,
        }

    def _attend(self, signal: dict[str, Any], features: dict[str, float]) -> float:
        # A voice always pulls harder than a noise of the same loudness.
        bias = 1.0 if features["is_voice"] else 0.7
        raw = 0.5 * features["loudness"] + 0.3 * features["onset"] + 0.2 * features["proximity"]
        return self._clamp(self.BASE_WEIGHT * bias * raw)

    def _encode(self, signal, features, salience, *, seen) -> Percept | None:
        if features["is_voice"]:
            speaker = signal.get("speaker") or "someone"
            label = f"voice:{speaker}"
        else:
            label = signal["label"]
        return Percept(
            sense=self.sense,
            label=label,
            features=features,
            salience=salience,
            confidence=self._clamp(0.5 + 0.45 * features["loudness"]),
            novelty=self._novelty(label, seen),
            spatial=(signal["x"], signal["y"]) if signal.get("x") is not None else None,
        )
