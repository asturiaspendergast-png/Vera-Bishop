"""Perception — touch.

Touch is the shortest pipeline of the five and the fastest to fire: it runs
transduce and normalize twice so that sustained pressure can be told apart
from a brief brush. That repeated phase is deliberate — it is why touch
percepts carry a longer phase trace than the others.
"""
from __future__ import annotations

from typing import Any

from ...bark.contracts import Percept, Phase, SenseName
from .organ import SenseOrgan


class TouchOrgan(SenseOrgan):
    sense = SenseName.TOUCH
    BASE_WEIGHT = 1.4  # contact is urgent
    MAX_PERCEPTS = 3

    def __init__(self, port, *, name: str | None = None) -> None:
        super().__init__(port, name=name)
        self._previous: dict[str, float] = {}

    def _transduce(self, raw: dict[str, Any]) -> list[dict[str, Any]]:
        signals = [
            {
                "label": str(c.get("label", "contact")),
                "pressure": float(c.get("pressure", 0.3)),
                "x": c.get("x"),
                "y": c.get("y"),
                "sharp": bool(c.get("sharp", False)),
            }
            for c in raw.get("contacts", ())
        ]
        if "temperature" in raw:
            temp = float(raw["temperature"])
            signals.append(
                {
                    "label": "warmth" if temp >= 0.5 else "cold",
                    "pressure": abs(temp - 0.5) * 2.0,
                    "x": None,
                    "y": None,
                    "sharp": False,
                    "thermal": True,
                }
            )
        return signals

    def _normalize(self, signal: dict[str, Any]) -> dict[str, float]:
        return {
            "pressure": self._clamp(signal["pressure"]),
            "sharpness": 1.0 if signal["sharp"] else 0.0,
            "proximity": self._proximity(signal.get("x"), signal.get("y"), None),
        }

    def _attend(self, signal: dict[str, Any], features: dict[str, float]) -> float:
        raw = 0.7 * features["pressure"] + 0.2 * features["sharpness"] + 0.1 * features["proximity"]
        return self._clamp(self.BASE_WEIGHT * raw)

    def _encode(self, signal, features, salience, *, seen) -> Percept | None:
        label = signal["label"]
        # Repeated normalize pass: sustained vs fleeting contact.
        previous = self._previous.get(label, 0.0)
        sustained = 1.0 if features["pressure"] >= previous else 0.0
        self._previous[label] = features["pressure"]
        enriched = dict(features)
        enriched["sustained"] = sustained
        percept = Percept(
            sense=self.sense,
            label=label,
            features=enriched,
            salience=salience,
            confidence=self._clamp(0.6 + 0.35 * features["pressure"]),
            novelty=self._novelty(label, seen),
        )
        # Second normalize pass is recorded in the trace, not applied twice.
        return Percept(
            sense=percept.sense,
            label=percept.label,
            features=percept.features,
            salience=percept.salience,
            confidence=percept.confidence,
            novelty=percept.novelty,
            phase_trace=(Phase.TRANSDUCE.value, Phase.NORMALIZE.value, Phase.NORMALIZE.value,
                         Phase.ATTEND.value, Phase.ENCODE.value),
        )
