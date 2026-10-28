"""Cognition — adapter for the live thought lattice (module 078).

The recovered 078 called ``seed_concept`` and ``active_concepts``, names the
v4.7 lattice used but this tree's :class:`ThoughtLattice` does not expose. The
adapter now supports both spellings, so recovered callers and the live lattice
can share one surface.

The adapter owns no state beyond the lattice it wraps. It is the only place
allowed to translate "concept" vocabulary between the two layers; everything
else talks to the adapter or to the lattice directly, not both.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from .lattice import ThoughtLattice

VERSION = 1


class ThoughtLatticeAdapter:
    """Bridge the v4.7 lattice vocabulary onto this tree's lattice."""

    def __init__(self, lattice: ThoughtLattice | None = None) -> None:
        self.lattice = lattice if lattice is not None else ThoughtLattice()

    def seed(self, concept: str, weight: float = 1.0) -> tuple[int, int]:
        """Seed a concept, accepting either lattice method spelling."""
        if hasattr(self.lattice, "seed"):
            return self.lattice.seed(concept, weight=weight)
        return self.lattice.seed_concept(concept, weight=weight)  # type: ignore[attr-defined]

    def seed_many(self, concepts: Iterable[tuple[str, float]]) -> int:
        return self.lattice.seed_many(concepts)

    def step(self) -> None:
        self.lattice.tick()

    def active(self, top_n: int = 5) -> list[tuple[str, float]]:
        if hasattr(self.lattice, "active"):
            return self.lattice.active(top_n=top_n)
        return self.lattice.active_concepts(top_n=top_n)  # type: ignore[attr-defined]

    def totals(self) -> dict[str, float]:
        return self.lattice.totals()

    def dominant(self) -> tuple[str | None, float]:
        return self.lattice.dominant()

    def snapshot(self, top_n: int = 5) -> dict[str, Any]:
        return {
            "tick": getattr(self.lattice, "tick_count", None),
            "dominant": self.dominant()[0],
            "active": self.active(top_n),
        }

    def to_dict(self) -> dict[str, Any]:
        return {"version": VERSION, "lattice": self.lattice.to_dict()}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ThoughtLatticeAdapter":
        if int(data.get("version", VERSION)) != VERSION:
            raise ValueError("unsupported thought lattice adapter version")
        return cls(ThoughtLattice.from_dict(data["lattice"]))


def _selftest() -> None:  # pragma: no cover
    adapter = ThoughtLatticeAdapter(ThoughtLattice(size=8))
    adapter.seed("cat", 0.8)
    assert adapter.active(1)
