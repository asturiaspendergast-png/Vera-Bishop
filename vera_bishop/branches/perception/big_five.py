"""Perception — the Big Five, fused.

Each organ reports independently. This module is the only place that combines
them, and it combines them conservatively: if an organ raises, its percepts
are dropped and the reason is recorded, rather than letting one broken sense
take down the rest of the tick.
"""
from __future__ import annotations

from typing import Iterable

from ...bark.contracts import PerceptSet, SenseName
from ...bark.ports import SensePort, WorldPort
from .hearing import HearingOrgan
from .organ import SenseOrgan
from .scent import ScentOrgan
from .sight import SightOrgan
from .taste import TasteOrgan
from .touch import TouchOrgan

ORGAN_CLASSES = {
    SenseName.SIGHT: SightOrgan,
    SenseName.HEARING: HearingOrgan,
    SenseName.TOUCH: TouchOrgan,
    SenseName.SCENT: ScentOrgan,
    SenseName.TASTE: TasteOrgan,
}


class BigFive:
    """All five senses, one tick."""

    def __init__(self, world: WorldPort, *, enabled: Iterable[SenseName] | None = None) -> None:
        self.world = world
        wanted = set(enabled) if enabled is not None else set(SenseName)
        self.organs: dict[SenseName, SenseOrgan] = {
            sense: ORGAN_CLASSES[sense](world.sense_source(sense))
            for sense in SenseName
            if sense in wanted
        }
        self.seen: set[str] = set()
        self.last_traces: dict[str, tuple[str, ...]] = {}

    def perceive(self, tick: int = 0) -> PerceptSet:
        result = PerceptSet(tick=tick)
        for sense, organ in self.organs.items():
            try:
                percepts = organ.perceive(seen=self.seen)
            except Exception as exc:  # one sense failing must not blind the others
                result.skipped[sense.value] = f"{type(exc).__name__}: {exc}"
                continue
            self.last_traces[sense.value] = organ.last_trace
            result.percepts.extend(percepts)
            self.seen.update(p.label for p in percepts)
        return result

    def trace_report(self) -> dict[str, tuple[str, ...]]:
        return dict(self.last_traces)
