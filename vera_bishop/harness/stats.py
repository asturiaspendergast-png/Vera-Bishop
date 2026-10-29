"""Harness — range and median.

For any metric a probe emits, describe the corpus with five numbers and one
ratio, then name what sits outside a balance band. Median rather than mean: one
15 MB artefact moves a mean by megabytes and says nothing about the rest.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

LOW = 0.5
HIGH = 2.0


@dataclass(frozen=True)
class Summary:
    count: int
    minimum: float
    p25: float
    median: float
    p75: float
    maximum: float
    ratio: float

    def band(self, low: float = LOW, high: float = HIGH) -> tuple[float, float]:
        return (self.median * low, self.median * high)

    def to_dict(self) -> dict:
        return {
            "count": self.count,
            "min": self.minimum,
            "p25": self.p25,
            "median": self.median,
            "p75": self.p75,
            "max": self.maximum,
            "ratio": self.ratio,
        }


def _percentile(ordered: list[float], q: float) -> float:
    """Linear interpolation between ranks — the same definition numpy calls its default."""
    if not ordered:
        raise ValueError("no values")
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * q
    lower, upper = math.floor(position), math.ceil(position)
    if lower == upper:
        return float(ordered[int(position)])
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def summarise(values) -> Summary:
    data = [float(value) for value in values]
    if not data:
        raise ValueError("no values")
    ordered = sorted(data)
    median = _percentile(ordered, 0.5)
    maximum = ordered[-1]
    if median > 0:
        ratio = maximum / median
    else:
        ratio = 1.0 if maximum == 0 else float("inf")
    return Summary(
        count=len(ordered),
        minimum=ordered[0],
        p25=_percentile(ordered, 0.25),
        median=median,
        p75=_percentile(ordered, 0.75),
        maximum=maximum,
        ratio=ratio,
    )


def outliers(values, *, low: float = LOW, high: float = HIGH) -> list[tuple[int, float]]:
    """``(index, value)`` for everything outside ``median × [low, high]``.

    Index is kept so the caller can name the file, lesson or probe the number
    came from — an outlier with no identity is trivia.
    """
    data = [float(value) for value in values]
    if not data:
        return []
    floor, ceiling = summarise(data).band(low, high)
    return [(index, value) for index, value in enumerate(data) if value < floor or value > ceiling]
