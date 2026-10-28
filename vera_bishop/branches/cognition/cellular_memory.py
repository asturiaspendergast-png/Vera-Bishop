"""Cognition — local-interaction cell field (module 071).

This is the recovered 071, completed rather than replaced. A cell carries four
continuous values (activation, salience, confidence, decay) and an optional
semantic label. Each step is synchronous: every cell reads *last* step's
neighbours, so the result does not depend on scan order.

It is deliberately **not** Conway's Game of Life. Nothing is born or dies; a
cell is a small leaky integrator, and activation spreads to its eight
neighbours and decays. That makes it cheap enough to tick beside attention and
deterministic enough to replay.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

VERSION = 1
SPREAD = 0.10


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


@dataclass
class CognitiveCell:
    activation: float = 0.0
    salience: float = 0.0
    confidence: float = 0.0
    decay: float = 0.05
    label: str | None = None

    def __post_init__(self) -> None:
        self.activation = _clamp(self.activation)
        self.salience = _clamp(self.salience)
        self.confidence = _clamp(self.confidence)
        self.decay = _clamp(self.decay)
        if self.label is not None:
            self.label = str(self.label)

    def to_dict(self) -> dict[str, Any]:
        return {
            "activation": self.activation,
            "salience": self.salience,
            "confidence": self.confidence,
            "decay": self.decay,
            "label": self.label,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CognitiveCell":
        return cls(
            activation=float(data.get("activation", 0.0)),
            salience=float(data.get("salience", 0.0)),
            confidence=float(data.get("confidence", 0.0)),
            decay=float(data.get("decay", 0.05)),
            label=data.get("label"),
        )


class CognitiveCellField:
    """A bounded 2-D field of leaky, labelled cells."""

    def __init__(self, width: int = 24, height: int = 24) -> None:
        if width < 1 or height < 1:
            raise ValueError("width and height must be >= 1")
        if width * height > 65_536:
            raise ValueError("field must be <= 65,536 cells")
        self.width = int(width)
        self.height = int(height)
        self.cells: list[list[CognitiveCell]] = [
            [CognitiveCell() for _ in range(self.width)] for _ in range(self.height)
        ]

    # -- access ---------------------------------------------------------------
    def cell(self, x: int, y: int) -> CognitiveCell:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError("cell coordinates outside the field")
        return self.cells[y][x]

    def seed(
        self,
        x: int,
        y: int,
        *,
        activation: float = 0.5,
        label: str | None = None,
        salience: float | None = None,
        confidence: float | None = None,
        decay: float | None = None,
    ) -> CognitiveCell:
        """Put activation at a cell, optionally naming what it represents."""
        cell = self.cell(x, y)
        cell.activation = max(cell.activation, _clamp(activation))
        if label is not None:
            cell.label = str(label)
        if salience is not None:
            cell.salience = _clamp(salience)
        if confidence is not None:
            cell.confidence = _clamp(confidence)
        if decay is not None:
            cell.decay = _clamp(decay)
        return cell

    def _neighbours(self, x: int, y: int) -> Iterable[CognitiveCell]:
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if not dx and not dy:
                    continue
                nx, ny = x + dx, y + dy
                if 0 <= nx < self.width and 0 <= ny < self.height:
                    yield self.cells[ny][nx]

    # -- one tick -------------------------------------------------------------
    def step(self) -> None:
        """Advance every cell by one synchronous step."""
        next_grid = [
            [CognitiveCell() for _ in range(self.width)] for _ in range(self.height)
        ]
        for y in range(self.height):
            for x in range(self.width):
                cell = self.cells[y][x]
                neighbours = list(self._neighbours(x, y))
                neighbour_activation = (
                    sum(n.activation for n in neighbours) / len(neighbours)
                    if neighbours else 0.0
                )
                activation = max(
                    0.0,
                    cell.activation * (1.0 - cell.decay)
                    + neighbour_activation * SPREAD,
                )
                next_grid[y][x] = CognitiveCell(
                    activation=activation,
                    salience=cell.salience,
                    confidence=cell.confidence,
                    decay=cell.decay,
                    label=cell.label,
                )
        self.cells = next_grid

    # -- summaries ------------------------------------------------------------
    @property
    def total_activation(self) -> float:
        return sum(cell.activation for row in self.cells for cell in row)

    def active(self, top_n: int = 5) -> list[dict[str, Any]]:
        """The strongest labelled or active cells, strongest first."""
        items = [
            {"x": x, "y": y, "label": cell.label, "activation": cell.activation,
             "salience": cell.salience, "confidence": cell.confidence}
            for y, row in enumerate(self.cells)
            for x, cell in enumerate(row)
            if cell.activation > 1e-6
        ]
        items.sort(key=lambda item: (-item["activation"], item["y"], item["x"]))
        return items[:max(0, int(top_n))]

    def snapshot(self) -> dict[str, Any]:
        return {
            "width": self.width,
            "height": self.height,
            "total": self.total_activation,
            "active": self.active(8),
        }

    # -- persistence ----------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "version": VERSION,
            "width": self.width,
            "height": self.height,
            "cells": [[cell.to_dict() for cell in row] for row in self.cells],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CognitiveCellField":
        if int(data.get("version", VERSION)) != VERSION:
            raise ValueError("unsupported cell field version")
        field = cls(width=int(data["width"]), height=int(data["height"]))
        rows = data.get("cells", [])
        if len(rows) != field.height or any(len(row) != field.width for row in rows):
            raise ValueError("cell grid does not match width/height")
        field.cells = [[CognitiveCell.from_dict(cell) for cell in row] for row in rows]
        return field

    def __len__(self) -> int:
        return self.width * self.height
