"""Bark — the one typed workspace.

A specialist is only useful if what it produces can be read by everything else.
This is the single place a request, a routing decision, a computation and an
answer are written down, in order, each with its provenance.

Two rules are enforced here rather than trusted to callers:

1. **No entry without provenance.** An unattributed value cannot be audited,
   so it is refused at the door instead of being cleaned up later.
2. **No verified entry without a stated check.** ``Verification.VERIFIED`` has
   a cost: someone must be able to name the independent method that agreed.
   An entry claiming verification with an empty ``detail`` is a contract error.

The workspace is bounded and append-only, like the codex: old entries are
dropped from the top when the cap is hit, and the count of dropped entries is
kept so "we only have the last 400" is visible rather than implied.
"""
from __future__ import annotations

from typing import Any, Iterator

from .contracts import Provenance, Verification, WorkspaceEntry
from .errors import DataContractError

KINDS = ("request", "decision", "computation", "conversion", "citation", "answer", "note")


class Workspace:
    """Append-only typed record of one request's whole journey."""

    def __init__(self, capacity: int = 400) -> None:
        self.capacity = capacity
        self._entries: list[WorkspaceEntry] = []
        self.dropped = 0

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterator[WorkspaceEntry]:
        return iter(self._entries)

    # ----------------------------------------------------------------- write
    def add(
        self,
        kind: str,
        content: str,
        *,
        provenance: Provenance,
        value: Any = None,
    ) -> WorkspaceEntry:
        if not kind or not kind.strip():
            raise DataContractError("workspace entry needs a kind")
        if not content or not content.strip():
            raise DataContractError("workspace entry needs content", context={"kind": kind})
        if provenance is None:  # pragma: no cover - defensive, signature requires it
            raise DataContractError("workspace entry needs provenance", context={"kind": kind})
        if not provenance.source or not provenance.source.strip():
            raise DataContractError(
                "workspace entry needs a non-empty provenance source", context={"kind": kind}
            )
        if provenance.verification is Verification.VERIFIED and not provenance.detail.strip():
            raise DataContractError(
                "a verified entry must state the check that verified it",
                context={"kind": kind, "source": provenance.source},
            )

        entry = WorkspaceEntry(kind=kind, content=content, value=value, provenance=provenance)
        self._entries.append(entry)
        while len(self._entries) > self.capacity:
            self._entries.pop(0)
            self.dropped += 1
        return entry

    # ------------------------------------------------------------------ read
    def entries(self, kind: str | None = None) -> list[WorkspaceEntry]:
        if kind is None:
            return list(self._entries)
        return [entry for entry in self._entries if entry.kind == kind]

    def last(self, kind: str | None = None) -> WorkspaceEntry | None:
        found = self.entries(kind)
        return found[-1] if found else None

    def answer(self) -> WorkspaceEntry | None:
        return self.last("answer")

    def verified(self) -> list[WorkspaceEntry]:
        return [
            entry
            for entry in self._entries
            if entry.provenance.verification is Verification.VERIFIED
        ]

    def unverified_answers(self) -> list[WorkspaceEntry]:
        """Answers nobody checked. Listed, not hidden: this is the review queue."""
        return [
            entry
            for entry in self.entries("answer")
            if entry.provenance.verification is not Verification.VERIFIED
        ]

    # ----------------------------------------------------------------- print
    def render(self) -> str:
        """The whole journey as text, because an unreadable audit is not an audit."""
        if not self._entries:
            return "(workspace empty)"
        lines = [
            f"workspace: {len(self._entries)} entries"
            + (f", {self.dropped} dropped" if self.dropped else ""),
            "",
        ]
        for number, entry in enumerate(self._entries, start=1):
            mark = {
                Verification.VERIFIED: "verified",
                Verification.UNVERIFIED: "unverified",
                Verification.UNAVAILABLE: "unavailable",
            }[entry.provenance.verification]
            lines.append(f"{number:02d} [{entry.kind}/{mark}] {entry.content}")
            origin = f"     source={entry.provenance.source} method={entry.provenance.method}"
            if entry.provenance.elapsed_ms:
                origin += f" {entry.provenance.elapsed_ms:.1f}ms"
            lines.append(origin)
            if entry.provenance.detail:
                lines.append(f"     check: {entry.provenance.detail}")
            for citation in entry.provenance.citations:
                lines.append(f"     cite: {citation}")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "capacity": self.capacity,
            "dropped": self.dropped,
            "entries": [entry.to_dict() for entry in self._entries],
        }
