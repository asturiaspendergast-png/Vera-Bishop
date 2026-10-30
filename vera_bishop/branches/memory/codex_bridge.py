"""Memory — the Codex bridge.

Long-term memory is the vendored ``veracodex`` engine, with two local
corrections in its file reader. This file is
the only place that knows about it, so the rest of the tree sees one small
port: remember, recall, cycle, count, ingest a folder.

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
from .ingestion import (
    DEFAULT_CHUNK_CHARS,
    DEFAULT_MAX_FILE_BYTES,
    DEFAULT_MAX_FILES,
    DEFAULT_MAX_PARTS,
    DEFAULT_MAX_TOTAL_BYTES,
    MAX_CHUNKED_FILE_BYTES,
    ingest_folder as _ingest_folder,
)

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
        # The label and the point are written as tags, not only as prose, so
        # recollection can read them back without parsing this sentence. If the
        # wording above ever changes, behaviour that depends on memory does not.
        tags = [sense, "percept", f"label:{percept.label}"]
        if percept.spatial is not None:
            tags.append(f"at:{percept.spatial[0]:.2f},{percept.spatial[1]:.2f}")
        return self.remember(
            content=content,
            kind=KIND_FOR_SENSE.get(sense, "episodic"),
            source=f"sense:{sense}",
            confidence=percept.confidence,
            verification="direct_observation",
            tags=tags,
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

    # ------------------------------------------------------- teaching a folder
    def ingest_folder(
        self,
        target: str | Path,
        *,
        scope: str | None = None,
        kind: str = "source",
        sensitivity: str = "local",
        verification: str = "unverified",
        tags: Iterable[str] = (),
        max_files: int = DEFAULT_MAX_FILES,
        max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
        max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
        include_hidden: bool = False,
        exclude: Iterable[str] = (),
        dry_run: bool = False,
        chunk_over_cap: bool = False,
        chunk_chars: int = DEFAULT_CHUNK_CHARS,
        max_chunked_bytes: int = MAX_CHUNKED_FILE_BYTES,
        max_parts: int = DEFAULT_MAX_PARTS,
    ) -> dict[str, Any]:
        """Ingest an allow-listed text tree into this bridge's scope.

        This is the same port the loop holds, so a host can teach her a folder
        without reaching past the memory branch. It is never called by a tick:
        a path is an explicit decision by whoever runs the command.
        """
        return _ingest_folder(
            self.service,
            target,
            scope=scope or self.scope,
            kind=kind,
            sensitivity=sensitivity,
            verification=verification,
            tags=tags,
            max_files=max_files,
            max_file_bytes=max_file_bytes,
            max_total_bytes=max_total_bytes,
            include_hidden=include_hidden,
            exclude=exclude,
            dry_run=dry_run,
            chunk_over_cap=chunk_over_cap,
            chunk_chars=chunk_chars,
            max_chunked_bytes=max_chunked_bytes,
            max_parts=max_parts,
        )

    # --------------------------------------------------------------- reads
    def recall(self, query: str, limit: int = 5, *, kind: str | None = None) -> list[dict[str, Any]]:
        """Recall by text, optionally within one memory kind.

        The kind filter is not decoration. Action notes and conflicts are
        ``procedural``/``conflict`` records that quote the same words as the
        percepts they followed, so an unfiltered search for "cat" returns a
        memory of *looking at* the cat ahead of a memory of seeing it. Anything
        that needs the sighting rather than the commentary has to ask for it.
        """
        if not query.strip():
            return []
        try:
            result = self.service.recall_memory(query=query, limit=limit, scope=self.scope, kind=kind)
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
        """Records in *this bridge's scope*, never the codex's whole file.

        A single codex home can hold more than one persona's scope: the QAZ
        persona reads its academy corpus (``qaz-academy``) out of the same
        database Vera uses. Reporting the file's total here claimed the other
        scope's records as Vera's, which is the reporting half of the same
        separation the reads enforce. The scoped read is one SQL count.
        """
        try:
            with self.service.db.connect() as connection:
                row = connection.execute(
                    "SELECT COUNT(*) FROM memories WHERE scope = ?", (self.scope,)
                ).fetchone()
            return int(row[0]) if row else 0
        except Exception:
            return 0

    def status(self) -> dict[str, Any]:
        """The codex's status, with ``records`` corrected to this scope.

        ``records_in_codex`` keeps the file-wide number, because a host that
        wants to know what is on disk should be able to ask; ``records`` means
        what every other caller of this port has always meant by it: how many
        memories Vera has.
        """
        report = self.service.status()
        try:
            report = dict(report)
            report["records_in_codex"] = report.get("records", 0)
            report["records"] = self.count()
        except Exception:  # pragma: no cover - status already returned
            pass
        return report

    def audit(self) -> dict[str, Any]:
        return self.service.audit_memory()
