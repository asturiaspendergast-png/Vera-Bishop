"""Domain types for Vera Codex: explicit, provenance-preserving memory records."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class MemoryKind(str, Enum):
    WORKING = "working"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    PROCEDURAL = "procedural"
    SPATIAL = "spatial"
    PROJECT = "project"
    PREFERENCE = "preference"
    SOURCE = "source"
    CONFLICT = "conflict"


class VerificationState(str, Enum):
    DIRECT_OBSERVATION = "direct_observation"
    USER_STATED = "user_stated"
    SOURCE_SUPPORTED = "source_supported"
    INFERRED = "inferred"
    HYPOTHESIS = "hypothesis"
    UNVERIFIED = "unverified"
    CONFLICTED = "conflicted"


class Sensitivity(str, Enum):
    PUBLIC = "public"
    LOCAL = "local"
    PRIVATE = "private"
    RESTRICTED = "restricted"


class LinkRelation(str, Enum):
    RELATED_TO = "related_to"
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    DERIVED_FROM = "derived_from"
    SUPERSEDES = "supersedes"


@dataclass(frozen=True, slots=True)
class MemoryRecord:
    memory_id: str
    kind: str
    content: str
    content_hash: str
    created_at: str
    relevant_at: str | None
    updated_at: str
    source: str
    evidence_refs: list[str]
    verification: str
    scope: str
    sensitivity: str
    confidence: float
    tags: list[str]
    expires_at: str | None
    review_at: str | None
    metadata: dict[str, Any]
    revision: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "memory_id": self.memory_id,
            "kind": self.kind,
            "content": self.content,
            "content_hash": self.content_hash,
            "created_at": self.created_at,
            "relevant_at": self.relevant_at,
            "updated_at": self.updated_at,
            "source": self.source,
            "evidence_refs": list(self.evidence_refs),
            "verification": self.verification,
            "scope": self.scope,
            "sensitivity": self.sensitivity,
            "confidence": self.confidence,
            "tags": list(self.tags),
            "expires_at": self.expires_at,
            "review_at": self.review_at,
            "metadata": dict(self.metadata),
            "revision": self.revision,
        }


@dataclass(frozen=True, slots=True)
class SearchHit:
    record: MemoryRecord
    score: float
    matched_terms: tuple[str, ...]
    exact_phrase: bool
    expanded_terms: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.record.to_dict(),
            "retrieval": {
                "score": round(self.score, 6),
                "matched_terms": list(self.matched_terms),
                "exact_phrase": self.exact_phrase,
                "expanded_terms": list(self.expanded_terms),
            },
        }


def parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    candidate = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(candidate)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)
