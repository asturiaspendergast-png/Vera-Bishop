"""Bark — ports. The tree talks to the world only through these protocols.

This is what keeps the branches swappable: the sandbox world, the Godot avatar
and the Android adapter all satisfy the same few shapes. If a new hardware
backend appears, it implements a port; no branch code changes.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Protocol, runtime_checkable

from .contracts import BodyState, Intent, Percept, PerceptSet, SenseName


@runtime_checkable
class SensePort(Protocol):
    """A source of raw modality data. Organs consume these, not the world."""

    sense: SenseName

    def sample(self) -> dict[str, Any]:
        """Return raw, unnormalized data for one tick of this modality."""
        ...


@runtime_checkable
class WorldPort(Protocol):
    """The environment Vera inhabits. Provides senses and accepts actions."""

    def sense_source(self, sense: SenseName) -> SensePort: ...

    def apply(self, intent: Intent, body: BodyState) -> Any: ...

    def advance(self) -> None: ...


@runtime_checkable
class MemoryPort(Protocol):
    """Long-term memory. The Codex satisfies this; so does the test double."""

    def remember(
        self,
        *,
        content: str,
        kind: str,
        source: str,
        confidence: float = 0.5,
        verification: str = "unverified",
        tags: Iterable[str] = (),
    ) -> str: ...

    def recall(
        self, query: str, limit: int = 5, *, kind: str | None = None
    ) -> list[dict[str, Any]]: ...

    def cycle(self, query: str, limit: int = 5) -> dict[str, Any]: ...

    def ingest_folder(
        self,
        target: str | Path,
        *,
        scope: str | None = None,
        dry_run: bool = False,
        chunk_over_cap: bool = False,
    ) -> dict[str, Any]: ...

    def count(self) -> int: ...


@runtime_checkable
class ActuatorPort(Protocol):
    """Anything that can carry out an action. The avatar is the main one."""

    name: str

    def execute(self, intent: Intent, body: BodyState) -> Any: ...


@runtime_checkable
class ExpressionPort(Protocol):
    def express(self, percepts: PerceptSet, affect: dict[str, float]) -> str: ...
