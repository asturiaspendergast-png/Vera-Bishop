"""Cognition — short-horizon numeric prediction (module 076).

The recovered 076 returned ``{"prediction": None, "confidence": 0.0}`` for any
input. This is a real, small predictor: a damped Holt-style level/trend model
with an error estimate.

It is intentionally not a learned neural model. It predicts one scalar (her
energy, in the live loop), has no dependencies, and is deterministic: the same
observations in the same order produce the same forecast. ``predict()`` does not
mutate; only ``observe()`` learns, so a caller may ask for a forecast as often
as it likes.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping

VERSION = 1


def _finite(value: Any, *, field_name: str = "value") -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{field_name} must be a finite number")
    return number


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


@dataclass(frozen=True)
class Prediction:
    value: float | None
    confidence: float
    samples: int
    trend: float
    method: str = "holt-level-trend"

    def __post_init__(self) -> None:
        if self.value is not None:
            object.__setattr__(self, "value", float(self.value))
        object.__setattr__(self, "confidence", _clamp(self.confidence))
        object.__setattr__(self, "samples", max(0, int(self.samples)))
        object.__setattr__(self, "trend", float(self.trend))

    def to_dict(self) -> dict[str, Any]:
        return {
            "prediction": self.value,
            "confidence": self.confidence,
            "samples": self.samples,
            "trend": self.trend,
            "method": self.method,
        }


class Predictor:
    """A one-step-ahead scalar predictor with bounded, inspectable state."""

    def __init__(self, *, alpha: float = 0.4, beta: float = 0.2,
                 max_samples: int = 256) -> None:
        if not 0.0 < alpha <= 1.0:
            raise ValueError("alpha must be in (0, 1]")
        if not 0.0 <= beta <= 1.0:
            raise ValueError("beta must be in [0, 1]")
        if max_samples < 1:
            raise ValueError("max_samples must be >= 1")
        self.alpha = float(alpha)
        self.beta = float(beta)
        self.max_samples = int(max_samples)
        self.level: float | None = None
        self.trend = 0.0
        self.samples = 0
        self.last_value: float | None = None
        self.error = 0.0

    @property
    def confidence(self) -> float:
        if self.samples < 2:
            return 0.0
        return _clamp(1.0 / (1.0 + max(0.0, self.error)))

    def observe(self, value: Any) -> Prediction:
        number = _finite(value)
        if self.level is None:
            self.level = number
            self.trend = 0.0
            self.error = 0.0
            self.samples = 1
            self.last_value = number
            return self.predict()

        forecast = self.level + self.trend
        error = abs(number - forecast)
        self.error = error if self.samples < 2 else 0.5 * error + 0.5 * self.error
        previous_level = self.level
        self.level = self.alpha * number + (1.0 - self.alpha) * forecast
        self.trend = self.beta * (self.level - previous_level) + (1.0 - self.beta) * self.trend
        self.samples = min(self.max_samples, self.samples + 1)
        self.last_value = number
        return self.predict()

    def predict(self, state: Any = None) -> Prediction:
        """Forecast the next value; an optional explicit state does not learn."""
        current = self.level
        if state is not None:
            if isinstance(state, Mapping):
                for key in ("value", "level", "energy"):
                    if key in state:
                        current = _finite(state[key])
                        break
                else:
                    raise ValueError("state mapping needs value, level or energy")
            else:
                current = _finite(state)
        if current is None:
            return Prediction(value=None, confidence=0.0, samples=0, trend=0.0)
        return Prediction(
            value=current + self.trend,
            confidence=self.confidence,
            samples=self.samples,
            trend=self.trend,
        )

    def reset(self) -> None:
        self.level = None
        self.trend = 0.0
        self.samples = 0
        self.last_value = None
        self.error = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": VERSION,
            "alpha": self.alpha,
            "beta": self.beta,
            "max_samples": self.max_samples,
            "level": self.level,
            "trend": self.trend,
            "samples": self.samples,
            "last_value": self.last_value,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Predictor":
        if int(data.get("version", VERSION)) != VERSION:
            raise ValueError("unsupported predictor version")
        predictor = cls(
            alpha=float(data.get("alpha", 0.4)),
            beta=float(data.get("beta", 0.2)),
            max_samples=int(data.get("max_samples", 256)),
        )
        predictor.level = (float(data["level"])
                           if data.get("level") is not None else None)
        predictor.trend = float(data.get("trend", 0.0))
        predictor.samples = max(0, int(data.get("samples", 0)))
        predictor.last_value = (float(data["last_value"])
                                if data.get("last_value") is not None else None)
        predictor.error = max(0.0, float(data.get("error", 0.0)))
        return predictor
