"""Cognition — the thought lattice.

Ported from the archived `core/thought_lattice.py` (Drive md5 `d907af18…`,
`Base/01_core_engine/core`), which is the one piece of the old build the living
tree never had. The idea is Thomas's and it is a good one: a small 2-D grid where
concepts diffuse and decay under cellular-automaton rules, so a background
"still thinking about it" trace costs neighbour counting instead of inference.

Three things changed in the port, and each is a law rather than a preference:

* **Deterministic.** The original placed concepts with `random.randrange`. Here a
  concept's slot is derived from its own name, so the same tick produces the same
  lattice and a test can assert it. Nothing in the tree reads a global RNG.
* **Synchronous.** The original ran on a daemon thread with a 2 s timer and JSON
  checkpoints. Threads make a tick unreplayable (Law L3's spirit: one ordered
  trace), so this ticks once inside `VeraLoop.tick` and persists only when asked.
* **Bounded.** Grid capped at 32, weights capped at 10, active list capped. Law L5
  applies to attention, and a background channel is attention.

What it is *not*: a neural network, a language model, or a claim that she thinks
in cellular automata. It is a cheap residual-activation field: what was attended
recently, how strongly it is still pulling, and what has faded out.

It is not write-only. At the start of every tick `Attention.select` reads
`totals()` and uses each label's activation as a bounded multiplier (at most
1.25, see `branches/cognition/attention.py`), so a held concept tilts what she
notices next — and loses to anything clearly more salient. The tick report carries
both the gains the field offered and the ones actually applied.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Iterable

#: Keep it small — the whole point is that this is cheaper than inference.
DEFAULT_SIZE = 24
MAX_SIZE = 32
DECAY = 0.92
MAX_WEIGHT = 10.0
QUIET = 0.05

#: Moore neighbourhood, fixed order so diffusion is reproducible.
NEIGHBOURS: tuple[tuple[int, int], ...] = (
    (-1, -1), (-1, 0), (-1, 1),
    (0, -1), (0, 1),
    (1, -1), (1, 0), (1, 1),
)


@dataclass
class Cell:
    concept: str | None = None
    weight: float = 0.0

    def to_dict(self) -> dict:
        return {"concept": self.concept, "weight": round(self.weight, 6)}

    @classmethod
    def from_dict(cls, data: dict) -> "Cell":
        return cls(concept=data.get("concept"), weight=float(data.get("weight", 0.0)))


class ThoughtLattice:
    """A residual-activation field with a torus topology."""

    def __init__(self, size: int = DEFAULT_SIZE) -> None:
        if not 2 <= int(size) <= MAX_SIZE:
            raise ValueError(f"lattice size must be within 2..{MAX_SIZE}")
        self.size = int(size)
        self.grid: list[list[Cell]] = [[Cell() for _ in range(self.size)] for _ in range(self.size)]
        self.tick_count = 0
        self.seeded = 0

    # ------------------------------------------------------------- placement
    def slot_for(self, concept: str) -> tuple[int, int]:
        """A stable position for a concept: its own hash, not a random draw."""
        digest = hashlib.sha256(concept.encode("utf-8")).digest()
        return digest[0] % self.size, digest[1] % self.size

    def seed(self, concept: str, weight: float = 1.0) -> tuple[int, int]:
        """Add weight for a concept at its slot, probing for a free neighbour."""
        weight = max(0.0, min(MAX_WEIGHT, float(weight)))
        if not concept or weight <= 0.0:
            return self.slot_for(concept or "")
        x, y = self.slot_for(concept)
        if self.grid[y][x].concept in (None, concept):
            cell = self.grid[y][x]
            cell.concept = concept
            cell.weight = min(MAX_WEIGHT, cell.weight + weight)
            self.seeded += 1
            return x, y
        for dy, dx in NEIGHBOURS:
            ny, nx = (y + dy) % self.size, (x + dx) % self.size
            if self.grid[ny][nx].concept in (None, concept):
                cell = self.grid[ny][nx]
                cell.concept = concept
                cell.weight = min(MAX_WEIGHT, cell.weight + weight)
                self.seeded += 1
                return nx, ny
        # Every neighbour is taken by something stronger: the concept waits its
        # turn rather than evicting a louder one. Losing is information too.
        return x, y

    def seed_many(self, concepts: Iterable[tuple[str, float]]) -> int:
        count = 0
        for concept, weight in concepts:
            self.seed(concept, weight)
            count += 1
        return count

    # ------------------------------------------------------------------ tick
    def tick(self) -> None:
        """One diffusion step: decay, spread, then collect the cells gone quiet.

        The archived version spread the *whole* 8% loss into eight neighbours and
        never collected cells below the quiet threshold, so total activation was
        conserved exactly: a seeded concept left a ring of 0.01-weight cells that
        kept it dominant forever. Measured on the port, that made a lattice
        unable to forget anything. Half the loss is now leaked (only 4% is handed
        to neighbours) and every cell under ``QUIET`` is emptied each tick, so a
        thought that is not reinforced actually fades.
        """
        spread = (1.0 - DECAY) / len(NEIGHBOURS) * 0.5
        new_grid = [[Cell(cell.concept, cell.weight) for cell in row] for row in self.grid]

        for y in range(self.size):
            for x in range(self.size):
                cell = self.grid[y][x]
                if cell.concept is None or cell.weight <= QUIET:
                    continue
                spread_weight = cell.weight * spread
                for dy, dx in NEIGHBOURS:
                    neighbour = new_grid[(y + dy) % self.size][(x + dx) % self.size]
                    if neighbour.concept is None or neighbour.weight < spread_weight:
                        neighbour.concept = cell.concept
                        neighbour.weight = max(neighbour.weight, spread_weight)
                new_grid[y][x].weight = cell.weight * DECAY

        for row in new_grid:
            for cell in row:
                if cell.weight <= QUIET:
                    cell.concept = None
                    cell.weight = 0.0

        self.grid = new_grid
        self.tick_count += 1

    # --------------------------------------------------------------- reading
    def totals(self) -> dict[str, float]:
        """Activation per concept, rounded to the precision the snapshot keeps."""
        result: dict[str, float] = {}
        for row in self.grid:
            for cell in row:
                if cell.concept:
                    result[cell.concept] = round(result.get(cell.concept, 0.0) + cell.weight, 6)
        return result

    def activation(self, concept: str) -> float:
        return round(self.totals().get(concept, 0.0), 4)

    def dominant(self) -> tuple[str | None, float]:
        totals = self.totals()
        if not totals:
            return None, 0.0
        concept = max(totals, key=lambda name: (totals[name], name))
        return concept, round(totals[concept], 4)

    def active(self, top_n: int = 5) -> list[tuple[str, float]]:
        totals = self.totals()
        ranked = sorted(totals.items(), key=lambda pair: (-pair[1], pair[0]))
        return [(name, round(weight, 4)) for name, weight in ranked[: max(0, top_n)]]

    # ----------------------------------------------------------- persistence
    def to_dict(self) -> dict:
        return {
            "version": 1,
            "size": self.size,
            "tick_count": self.tick_count,
            "grid": [[cell.to_dict() for cell in row] for row in self.grid],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ThoughtLattice":
        lattice = cls(size=int(data.get("size", DEFAULT_SIZE)))
        lattice.tick_count = int(data.get("tick_count", 0))
        grid = data.get("grid") or []
        if len(grid) == lattice.size and all(len(row) == lattice.size for row in grid):
            lattice.grid = [[Cell.from_dict(cell) for cell in row] for row in grid]
        return lattice
