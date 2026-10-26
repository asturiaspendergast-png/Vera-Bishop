"""Memory — the Codex bridge.

Long-term memory is the vendored ``veracodex`` engine, unchanged. This file is
the only place that knows about it, so the rest of the tree sees one small
port: remember, recall, cycle, count.

Why bridge rather than reimplement: the codex already does the hard part
correctly. It stores content verbatim, hashes it, keeps revisions, refuses to
auto-resolve contradictions, budgets its own operations, and persists the
Möbius cycle across restarts. Reimplementing that here would be how the
project got lost the first time.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from ...bark.errors import MemorySystemError
from ...vendor.veracodex import MemoryService
from ...vendor.veracodex.errors import VeraCodexError

#: Percept kinds map onto the codex vocabulary. There is no invented category.
KIND_FOR_SENSE = {
    "sight": "spatial",
    "hearing": "episodic",
    "touch": "episodic",
    "scent": "spatial",
    "taste": "episodic",
}


class CodexBridge:
    def __init__(self, home: str | Path | None = None, *, scope: str = "vera-bishop") -> None:
        self.home = Path(home) if home else None
        self.scope = scope
        try:
            self.service = MemoryService(self.home)
        except Exception as exc:  # pragma: no cover - construction failure is fatal
            raise MemorySystemError(f"Codex could not be opened: {exc}") from exc

    # -------------------------------------------------------------- writes
    def remember(
        self,
        *,
        content: str,
        kind: str = "episodic",
        source: str = "vera",
        confidence: float = 0.5,
        verification: str = "direct_observation",
        tags: Iterable[str] = (),
    ) -> str:
        try:
            result = self.service.inscribe_memory(
                content=content,
                kind=kind,
                source=source,
                confidence=confidence,
                verification=verification,
                scope=self.scope,
                tags=list(tags),
                sensitivity="local",
            )
        except VeraCodexError as exc:
            raise MemorySystemError(f"Codex refused the write: {exc}") from exc
        return result["record"]["memory_id"]

    def remember_percept(self, percept: Any) -> str:
        sense = percept.sense.value if hasattr(percept.sense, "value") else str(percept.sense)
        content = (
            f"[{sense}] {percept.label} | salience={percept.salience:.3f} "
            f"confidence={percept.confidence:.3f} novelty={percept.novelty:.3f} "
            f"spatial={percept.spatial}"
        )
        return self.remember(
            content=content,
            kind=KIND_FOR_SENSE.get(sense, "episodic"),
            source=f"sense:{sense}",
            confidence=percept.confidence,
            verification="direct_observation",
            tags=[sense, "percept"],
        )

    def remember_contradiction(self, claim: str, forward: bool, reverse: bool) -> str:
        content = (
            f"CONFLICT on claim {claim!r}: forward={forward} reverse={reverse}. "
            "Not resolved. Both traversals are recorded; nothing was overwritten."
        )
        return self.remember(
            content=content,
            kind="conflict",
            source="mobius",
            confidence=0.5,
            verification="conflicted",
            tags=["mobius", "unresolved"],
        )

    # --------------------------------------------------------------- reads
    def recall(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        if not query.strip():
            return []
        try:
            result = self.service.recall_memory(query=query, limit=limit, scope=self.scope)
        except VeraCodexError:
            return []
        return result.get("results", [])

    def cycle(self, query: str, limit: int = 5) -> dict[str, Any]:
        if not query.strip():
            return {"results": [], "review_candidates": [], "note": "empty query"}
        try:
            return self.service.run_mobius_cycle(query=query, limit=limit)
        except VeraCodexError as exc:
            return {"results": [], "review_candidates": [], "error": str(exc)}

    def count(self) -> int:
        try:
            return int(self.service.status().get("records", 0))
        except Exception:
            return 0

    def status(self) -> dict[str, Any]:
        return self.service.status()

    def audit(self) -> dict[str, Any]:
        return self.service.audit_memory()
