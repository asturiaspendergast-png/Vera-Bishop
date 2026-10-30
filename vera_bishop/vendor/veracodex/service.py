"""Persistent memory operations for Vera Codex."""
from __future__ import annotations

import json
from contextlib import closing
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .database import Database
from .domain import (
    LinkRelation,
    MemoryKind,
    MemoryRecord,
    Sensitivity,
    VerificationState,
    parse_utc,
    utc_now,
)
from .errors import MemoryNotFound, ScanLimitExceeded, ValidationError
from .retrieval import ConceptExpandedRetriever
from .text import content_digest

MAX_CONTENT_BYTES = 1_000_000
MAX_SCAN_RECORDS = 10_000
MAX_TAGS = 128
MAX_EVIDENCE_REFS = 128


def _json_load(value: str, default: Any) -> Any:
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default


def _validate_iso(value: str | None, field_name: str) -> str | None:
    if value is None or value == "":
        return None
    try:
        parse_utc(value)
    except (ValueError, TypeError) as exc:
        raise ValidationError(f"{field_name} must be an ISO-8601 date/time.") from exc
    return value


class MemoryService:
    def __init__(self, home: str | Path | None = None, *, max_scan_records: int = MAX_SCAN_RECORDS):
        self.db = Database(home)
        self.db.initialize()
        self.max_scan_records = max(1, min(int(max_scan_records), MAX_SCAN_RECORDS))
        self.retriever = ConceptExpandedRetriever()

    @staticmethod
    def record_from_row(row: sqlite3.Row | dict[str, Any]) -> MemoryRecord:
        return MemoryRecord(
            memory_id=row["memory_id"],
            kind=row["kind"],
            content=row["content"],
            content_hash=row["content_hash"],
            created_at=row["created_at"],
            relevant_at=row["relevant_at"],
            updated_at=row["updated_at"],
            source=row["source"],
            evidence_refs=_json_load(row["evidence_refs_json"], []),
            verification=row["verification"],
            scope=row["scope"],
            sensitivity=row["sensitivity"],
            confidence=float(row["confidence"]),
            tags=_json_load(row["tags_json"], []),
            expires_at=row["expires_at"],
            review_at=row["review_at"],
            metadata=_json_load(row["metadata_json"], {}),
            revision=int(row["revision"]),
        )

    @staticmethod
    def _enum_value(value: Any, enum_cls: Any, field_name: str) -> str:
        candidate = value.value if hasattr(value, "value") else str(value)
        choices = {entry.value for entry in enum_cls}
        if candidate not in choices:
            raise ValidationError(f"Invalid {field_name}: {candidate!r}. Allowed: {', '.join(sorted(choices))}.")
        return candidate

    @staticmethod
    def _clean_string_list(values: Iterable[str] | None, *, field_name: str, maximum: int) -> list[str]:
        if isinstance(values, str):
            values = [values]
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in values or []:
            item = str(raw).strip()
            if not item:
                continue
            if len(item) > 2048:
                raise ValidationError(f"Each {field_name} item must be at most 2048 characters.")
            key = item.casefold()
            if key not in seen:
                seen.add(key)
                cleaned.append(item)
        if len(cleaned) > maximum:
            raise ValidationError(f"At most {maximum} {field_name} entries are allowed.")
        return cleaned

    def inscribe_memory(
        self,
        *,
        content: str,
        kind: str = "semantic",
        source: str = "unspecified",
        evidence_refs: Iterable[str] | None = None,
        verification: str = "unverified",
        scope: str = "default",
        sensitivity: str = "local",
        confidence: float = 0.5,
        tags: Iterable[str] | None = None,
        relevant_at: str | None = None,
        expires_at: str | None = None,
        review_at: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(content, str) or not content.strip():
            raise ValidationError("Memory content must be a non-empty string.")
        content_bytes = len(content.encode("utf-8"))
        if content_bytes > MAX_CONTENT_BYTES:
            raise ValidationError(f"Memory content exceeds {MAX_CONTENT_BYTES} UTF-8 bytes.")
        source = str(source).strip() or "unspecified"
        if len(source) > 4096:
            raise ValidationError("Source labels must be at most 4096 characters.")
        kind = self._enum_value(kind, MemoryKind, "memory kind")
        verification = self._enum_value(verification, VerificationState, "verification state")
        sensitivity = self._enum_value(sensitivity, Sensitivity, "sensitivity")
        scope = str(scope).strip()
        if not scope or len(scope) > 256:
            raise ValidationError("Scope must contain 1–256 non-whitespace characters.")
        confidence = float(confidence)
        if not 0.0 <= confidence <= 1.0:
            raise ValidationError("Confidence must be between 0.0 and 1.0.")
        refs = self._clean_string_list(evidence_refs, field_name="evidence references", maximum=MAX_EVIDENCE_REFS)
        tags_list = self._clean_string_list(tags, field_name="tags", maximum=MAX_TAGS)
        relevant_at = _validate_iso(relevant_at, "relevant_at")
        expires_at = _validate_iso(expires_at, "expires_at")
        review_at = _validate_iso(review_at, "review_at")
        meta = metadata or {}
        if not isinstance(meta, dict):
            raise ValidationError("metadata must be a JSON object.")
        try:
            metadata_json = json.dumps(meta, ensure_ascii=False, sort_keys=True)
        except (TypeError, ValueError) as exc:
            raise ValidationError("metadata must contain JSON-serializable values.") from exc
        if len(metadata_json.encode("utf-8")) > 65536:
            raise ValidationError("metadata must not exceed 64 KiB.")

        now = utc_now()
        memory_id = uuid.uuid4().hex
        digest = content_digest(content)
        values = (
            memory_id, kind, content, digest, now, relevant_at, now, source,
            json.dumps(refs, ensure_ascii=False), verification, scope, sensitivity,
            confidence, json.dumps(tags_list, ensure_ascii=False), expires_at,
            review_at, metadata_json, 1,
        )
        with self.db.transaction() as connection:
            connection.execute(
                "INSERT INTO memories(memory_id, kind, content, content_hash, created_at, relevant_at, updated_at, "
                "source, evidence_refs_json, verification, scope, sensitivity, confidence, tags_json, expires_at, "
                "review_at, metadata_json, revision) VALUES(" + ",".join("?" for _ in values) + ")",
                values,
            )
            self.db.append_audit(connection, "memory.inscribed", memory_id, {"kind": kind, "scope": scope})
        return {"created": True, "record": self.inspect_memory(memory_id)}

    def inspect_memory(self, memory_id: str) -> dict[str, Any]:
        with self.db.connect() as connection:
            row = connection.execute("SELECT * FROM memories WHERE memory_id = ?", (memory_id,)).fetchone()
        if row is None:
            raise MemoryNotFound(f"Memory not found: {memory_id}")
        return self.record_from_row(row).to_dict()

    def find_source_records(self, *, source: str, scope: str) -> list[dict[str, Any]]:
        """Return recent records with the same source label and scope for idempotent file ingestion."""
        with self.db.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM memories WHERE source = ? AND scope = ? ORDER BY created_at DESC, memory_id DESC LIMIT 50",
                (source, scope),
            ).fetchall()
        return [self.record_from_row(row).to_dict() for row in rows]

    def find_source_prefix_records(
        self, *, prefix: str, scope: str, limit: int = 500
    ) -> list[dict[str, Any]]:
        """Return every record whose source label starts with ``prefix``.

        Chunked sources carry their part count in the label
        (``#part-0007-of-0029``), so a file that grows or shrinks a part changes
        every label at once. Matching on the prefix lets a re-ingest find the
        previous generation of *that file* even when no exact label survives,
        which is what makes orphaned parts impossible rather than unlikely.
        """
        escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        with self.db.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM memories WHERE scope = ? AND source LIKE ? ESCAPE '\\' "
                "ORDER BY created_at DESC, memory_id DESC LIMIT ?",
                (scope, escaped + "%", max(1, int(limit))),
            ).fetchall()
        return [self.record_from_row(row).to_dict() for row in rows]

    def _load_records(
        self,
        *,
        kind: str | None = None,
        scope: str | None = None,
        order: str = "ASC",
        max_records: int | None = None,
        include_superseded: bool = False,
    ) -> list[MemoryRecord]:
        """Load records, by default only the current generation.

        A record that another record links to with ``supersedes`` is history: it
        stays readable by id and by exact source lookup, but it is not memory in
        the present tense. Re-ingesting a changed file therefore cannot make one
        citation resolve to two answers.
        """
        if order not in {"ASC", "DESC"}:
            raise ValidationError("Record order must be ASC or DESC.")
        cap = min(max_records or self.max_scan_records, self.max_scan_records)
        clauses: list[str] = []
        params: list[Any] = []
        if not include_superseded:
            clauses.append(
                "memory_id NOT IN (SELECT related_id FROM memory_links WHERE relation = 'supersedes')"
            )
        if kind:
            clauses.append("kind = ?")
            params.append(self._enum_value(kind, MemoryKind, "memory kind"))
        if scope:
            clauses.append("scope = ?")
            params.append(scope)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.db.connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM memories{where} ORDER BY created_at {order}, memory_id {order} LIMIT ?",
                (*params, cap + 1),
            ).fetchall()
        if len(rows) > cap:
            raise ScanLimitExceeded(
                f"Search would scan more than the configured {cap} records. Filter by kind/scope or raise the local policy cap."
            )
        return [self.record_from_row(row) for row in rows]

    def recall_memory(
        self, *, query: str, limit: int = 10, kind: str | None = None, scope: str | None = None,
        orientation: str = "forward",
    ) -> dict[str, Any]:
        records = self._load_records(kind=kind, scope=scope, order="ASC" if orientation == "forward" else "DESC")
        hits = self.retriever.search(records, query, limit=limit, orientation=orientation)
        return {
            "query": query,
            "orientation": orientation,
            "records_scanned": len(records),
            "match_count": len(hits),
            "results": [hit.to_dict() for hit in hits],
            "retrieval_mode": "offline concept-expanded BM25-style retrieval; curated aliases plus exact lexical evidence; no embedding model or external service",
            "query_expansion": self.retriever.expand_query(query),
            "limits": "Concept aliases can improve recall but do not establish semantic equivalence or factual truth.",
        }

    def revise_memory(
        self,
        *,
        memory_id: str,
        reason: str,
        content: str | None = None,
        confidence: float | None = None,
        verification: str | None = None,
        source: str | None = None,
        tags: Iterable[str] | None = None,
        review_at: str | None = None,
        expires_at: str | None = None,
    ) -> dict[str, Any]:
        reason = str(reason).strip()
        if not reason:
            raise ValidationError("A revision reason is required.")
        review_at = _validate_iso(review_at, "review_at") if review_at is not None else None
        expires_at = _validate_iso(expires_at, "expires_at") if expires_at is not None else None
        with self.db.transaction() as connection:
            row = connection.execute("SELECT * FROM memories WHERE memory_id = ?", (memory_id,)).fetchone()
            if row is None:
                raise MemoryNotFound(f"Memory not found: {memory_id}")
            old = self.record_from_row(row)
            metadata = old.metadata if isinstance(old.metadata, dict) else {}
            codex_artifact = metadata.get("codex_artifact") if isinstance(metadata, dict) else None
            if content is not None and isinstance(codex_artifact, dict):
                policy = codex_artifact.get("content_policy")
                status = codex_artifact.get("status")
                if policy in {"immutable_body", "append_only", "sealed"} or status in {"sealed", "archived"}:
                    raise ValidationError(
                        f"Typed Codex artifact {codex_artifact.get('artifact_type', 'unknown')!r} "
                        f"is body-protected by policy {policy!r} and status {status!r}. "
                        "Create a new artifact instead of changing the body."
                    )
            updated = old.to_dict()
            if content is not None:
                if not content.strip():
                    raise ValidationError("Revised content must be non-empty.")
                if len(content.encode("utf-8")) > MAX_CONTENT_BYTES:
                    raise ValidationError(f"Revised content exceeds {MAX_CONTENT_BYTES} UTF-8 bytes.")
                updated["content"] = content
                updated["content_hash"] = content_digest(content)
            if confidence is not None:
                confidence = float(confidence)
                if not 0.0 <= confidence <= 1.0:
                    raise ValidationError("Confidence must be between 0.0 and 1.0.")
                updated["confidence"] = confidence
            if verification is not None:
                updated["verification"] = self._enum_value(verification, VerificationState, "verification state")
            if source is not None:
                source = str(source).strip() or "unspecified"
                if len(source) > 4096:
                    raise ValidationError("Source labels must be at most 4096 characters.")
                updated["source"] = source
            if tags is not None:
                updated["tags"] = self._clean_string_list(tags, field_name="tags", maximum=MAX_TAGS)
            if review_at is not None:
                updated["review_at"] = review_at
            if expires_at is not None:
                updated["expires_at"] = expires_at
            snapshot = json.dumps(old.to_dict(), ensure_ascii=False, sort_keys=True)
            connection.execute(
                "INSERT INTO memory_revisions(memory_id, revision_number, snapshot_json, reason, created_at) VALUES(?, ?, ?, ?, ?)",
                (memory_id, old.revision, snapshot, reason, utc_now()),
            )
            now = utc_now()
            connection.execute(
                "UPDATE memories SET content = ?, content_hash = ?, updated_at = ?, source = ?, verification = ?, "
                "confidence = ?, tags_json = ?, review_at = ?, expires_at = ?, revision = ? WHERE memory_id = ?",
                (
                    updated["content"], updated["content_hash"], now, updated["source"], updated["verification"],
                    updated["confidence"], json.dumps(updated["tags"], ensure_ascii=False), updated["review_at"],
                    updated["expires_at"], old.revision + 1, memory_id,
                ),
            )
            self.db.append_audit(connection, "memory.revised", memory_id, {"revision": old.revision + 1, "reason": reason})
        return self.inspect_memory(memory_id)

    def erase_memory(self, *, memory_id: str, reason: str) -> dict[str, Any]:
        reason = str(reason).strip()
        if not reason:
            raise ValidationError("A deletion reason is required.")
        with self.db.transaction() as connection:
            row = connection.execute("SELECT memory_id FROM memories WHERE memory_id = ?", (memory_id,)).fetchone()
            if row is None:
                raise MemoryNotFound(f"Memory not found: {memory_id}")
            # The audit event stores only an identifier and reason, never the deleted content.
            self.db.append_audit(connection, "memory.erased", memory_id, {"reason": reason, "content_retained": False})
            connection.execute("DELETE FROM memories WHERE memory_id = ?", (memory_id,))
        return {"erased": True, "memory_id": memory_id, "content_retained": False}

    def link_memories(
        self, *, memory_id: str, related_id: str, relation: str = "related_to", reason: str = ""
    ) -> dict[str, Any]:
        relation = self._enum_value(relation, LinkRelation, "link relation")
        if memory_id == related_id:
            raise ValidationError("A memory cannot link to itself.")
        reason = str(reason).strip()
        with self.db.transaction() as connection:
            ids = {
                row["memory_id"] for row in connection.execute(
                    "SELECT memory_id FROM memories WHERE memory_id IN (?, ?)", (memory_id, related_id)
                ).fetchall()
            }
            if memory_id not in ids:
                raise MemoryNotFound(f"Memory not found: {memory_id}")
            if related_id not in ids:
                raise MemoryNotFound(f"Memory not found: {related_id}")
            now = utc_now()
            connection.execute(
                "INSERT OR REPLACE INTO memory_links(memory_id, related_id, relation, reason, created_at) VALUES(?, ?, ?, ?, ?)",
                (memory_id, related_id, relation, reason, now),
            )
            if relation == LinkRelation.CONTRADICTS.value:
                connection.execute(
                    "INSERT OR REPLACE INTO memory_links(memory_id, related_id, relation, reason, created_at) VALUES(?, ?, ?, ?, ?)",
                    (related_id, memory_id, relation, reason, now),
                )
            self.db.append_audit(connection, "memory.linked", memory_id, {"related_id": related_id, "relation": relation})
        return {"memory_id": memory_id, "related_id": related_id, "relation": relation, "reason": reason}

    def list_conflicts(self) -> dict[str, Any]:
        with self.db.connect() as connection:
            rows = connection.execute(
                "SELECT a.memory_id AS left_id, a.kind AS left_kind, a.content AS left_content, "
                "b.memory_id AS right_id, b.kind AS right_kind, b.content AS right_content, "
                "l.reason AS reason, l.created_at AS linked_at "
                "FROM memory_links l JOIN memories a ON a.memory_id = l.memory_id "
                "JOIN memories b ON b.memory_id = l.related_id "
                "WHERE l.relation = 'contradicts' AND l.memory_id < l.related_id "
                "ORDER BY l.created_at DESC"
            ).fetchall()
        return {
            "conflict_count": len(rows),
            "conflicts": [dict(row) for row in rows],
            "resolution_policy": "Conflicting records remain visible side by side. This system does not silently choose a winner.",
        }

    def audit_memory(self) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self.db.connect() as connection:
            rows = connection.execute("SELECT memory_id, content, content_hash, review_at, expires_at FROM memories").fetchall()
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            foreign_key_errors = [tuple(row) for row in connection.execute("PRAGMA foreign_key_check").fetchall()]
            revisions = int(connection.execute("SELECT COUNT(*) FROM memory_revisions").fetchone()[0])
            conflict_count = int(connection.execute("SELECT COUNT(*) FROM memory_links WHERE relation = 'contradicts' AND memory_id < related_id").fetchone()[0])
        mismatches: list[str] = []
        review_due: list[str] = []
        expired: list[str] = []
        for row in rows:
            if content_digest(row["content"]) != row["content_hash"]:
                mismatches.append(row["memory_id"])
            review_time = None
            expiry_time = None
            try:
                review_time = parse_utc(row["review_at"])
                expiry_time = parse_utc(row["expires_at"])
            except (ValueError, TypeError):
                mismatches.append(row["memory_id"])
            if review_time is not None and review_time <= now:
                review_due.append(row["memory_id"])
            if expiry_time is not None and expiry_time <= now:
                expired.append(row["memory_id"])
        return {
            "integrity_check": integrity,
            "records_checked": len(rows),
            "content_hash_mismatches": mismatches,
            "foreign_key_errors": foreign_key_errors,
            "revision_snapshots": revisions,
            "conflict_pairs": conflict_count,
            "review_due_ids": review_due,
            "expired_ids": expired,
            "ok": integrity == "ok" and not mismatches and not foreign_key_errors,
        }

    def status(self) -> dict[str, Any]:
        with self.db.connect() as connection:
            total = int(connection.execute("SELECT COUNT(*) FROM memories").fetchone()[0])
            by_kind = {row["kind"]: int(row["count"]) for row in connection.execute(
                "SELECT kind, COUNT(*) AS count FROM memories GROUP BY kind ORDER BY kind"
            ).fetchall()}
            by_sensitivity = {row["sensitivity"]: int(row["count"]) for row in connection.execute(
                "SELECT sensitivity, COUNT(*) AS count FROM memories GROUP BY sensitivity ORDER BY sensitivity"
            ).fetchall()}
            state = connection.execute("SELECT * FROM mobius_state WHERE singleton_id = 1").fetchone()
            cycle_history = int(connection.execute("SELECT COUNT(*) FROM mobius_cycles").fetchone()[0])
            revision_count = int(connection.execute("SELECT COUNT(*) FROM memory_revisions").fetchone()[0])
        return {
            "application": "Vera Codex — Möbius Memory Engine",
            "database": str(self.db.db_path),
            "records": total,
            "records_by_kind": by_kind,
            "records_by_sensitivity": by_sensitivity,
            "revision_snapshots": revision_count,
            "mobius": {
                "completed_cycles": int(state["cycle_count"]),
                "next_orientation": state["orientation"],
                "cursor_id": state["cursor_id"],
                "last_result_ids": _json_load(state["last_result_ids_json"], []),
                "last_review_ids": _json_load(state["last_review_ids_json"], []),
                "updated_at": state["updated_at"],
                "persisted_cycle_records": cycle_history,
            },
        }

    def mana_history(self) -> dict[str, Any]:
        from .mana import ManaBudget, mana_status
        return mana_status(self.db, ManaBudget())

    def export_bundle(self, destination: str | Path, *, include_restricted: bool = False) -> dict[str, Any]:
        target = Path(destination).expanduser().resolve()
        protected = {self.db.db_path, Path(str(self.db.db_path) + "-wal"), Path(str(self.db.db_path) + "-shm"), Path(str(self.db.db_path) + "-journal")}
        if target in protected:
            raise ValidationError("Export destination cannot overwrite the active database or its SQLite sidecars.")
        target.parent.mkdir(parents=True, exist_ok=True)
        with self.db.connect() as connection:
            if include_restricted:
                rows = connection.execute("SELECT * FROM memories ORDER BY created_at, memory_id").fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM memories WHERE sensitivity <> 'restricted' ORDER BY created_at, memory_id"
                ).fetchall()
            records = [self.record_from_row(row).to_dict() for row in rows]
            included_ids = {record["memory_id"] for record in records}
            links = [dict(row) for row in connection.execute(
                "SELECT memory_id, related_id, relation, reason, created_at FROM memory_links ORDER BY created_at"
            ).fetchall() if row["memory_id"] in included_ids and row["related_id"] in included_ids]
        bundle = {
            "format": "vera-codex-memory-export",
            "format_version": 1,
            "exported_at": utc_now(),
            "restricted_records_included": bool(include_restricted),
            "records": records,
            "links": links,
        }
        temporary = target.with_name(target.name + ".tmp")
        try:
            temporary.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
            try:
                temporary.chmod(0o600)
            except OSError:
                pass
            os.replace(temporary, target)
        finally:
            if temporary.exists():
                temporary.unlink()
        return {"path": str(target), "records_exported": len(records), "links_exported": len(links), "restricted_included": bool(include_restricted), "bytes_written": target.stat().st_size}

    def backup_memory(self, destination: str | Path) -> dict[str, Any]:
        target = Path(destination).expanduser().resolve()
        protected = {self.db.db_path, Path(str(self.db.db_path) + "-wal"), Path(str(self.db.db_path) + "-shm"), Path(str(self.db.db_path) + "-journal")}
        if target in protected:
            raise ValidationError("Backup destination cannot overwrite the active database or its SQLite sidecars.")
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".tmp")
        if temporary.exists():
            temporary.unlink()
        try:
            with self.db.connect() as source, closing(sqlite3.connect(temporary)) as backup:
                source.backup(backup)
                backup.commit()
            os.replace(temporary, target)
        finally:
            if temporary.exists():
                temporary.unlink()
        try:
            target.chmod(0o600)
        except OSError:
            pass
        return {"path": str(target), "bytes": target.stat().st_size, "format": "SQLite consistent backup"}

    def run_mobius_cycle(self, *, query: str, limit: int = 8) -> dict[str, Any]:
        from .mobius import run_mobius_cycle
        return run_mobius_cycle(self, query=query, limit=limit)


