"""Versioned spell registry: declared operations with inputs, permissions, mana, and results."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

from .errors import ManaLimitExceeded, PermissionDenied, SpellNotFound, ValidationError
from .mana import ManaBudget, ManaVector
from .text import tokenize
from .ingestion import ingest_text_file, _is_allowed_text_file, _is_sensitive_name
from .wards import InputWard, ManaWard, PermissionWard

Handler = Callable[[Any, dict[str, Any]], Any]
Estimator = Callable[[dict[str, Any], Any], ManaVector]


@dataclass(frozen=True, slots=True)
class SpellDefinition:
    name: str
    version: str
    description: str
    permission: str
    required_fields: tuple[str, ...]
    preconditions: tuple[str, ...]
    estimate: Estimator
    handler: Handler

    def public_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "permission": self.permission,
            "required_fields": list(self.required_fields),
            "preconditions": list(self.preconditions),
            "mana_estimator": self.estimate.__name__,
            "handler": self.handler.__name__,
        }


def _no_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    return ManaVector(compute_units=5, time_ms=5)


def _inscribe_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    size = len(str(payload.get("content", "")).encode("utf-8"))
    return ManaVector(compute_units=10 + size // 64, storage_bytes=size + 1024, time_ms=40 + size // 1024)


def _ingest_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    from pathlib import Path
    from .service import MAX_CONTENT_BYTES

    path = Path(str(payload.get("path", ""))).expanduser()
    if path.is_symlink():
        raise ValidationError("Symbolic links are not ingested.")
    if not path.is_file() or not _is_allowed_text_file(path) or _is_sensitive_name(path):
        raise ValidationError("Ingestion requires an allow-listed, non-sensitive text file.")
    size = path.stat().st_size
    if size < 1 or size > MAX_CONTENT_BYTES:
        raise ValidationError(f"File size must be between 1 and {MAX_CONTENT_BYTES} bytes.")
    return ManaVector(compute_units=15 + size // 64, storage_bytes=size + 1024, time_ms=60 + size // 1024)


def _recall_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    term_count = max(1, len(set(tokenize(str(payload.get("query", ""))))))
    count = service.status()["records"]
    scans = min(count, service.max_scan_records)
    return ManaVector(compute_units=25 + (scans * term_count) // 10, time_ms=100 + scans // 2)


def _revise_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    size = len(str(payload.get("content", "")).encode("utf-8")) if payload.get("content") is not None else 512
    return ManaVector(compute_units=30 + size // 64, storage_bytes=size + 1024, time_ms=60 + size // 1024)


def _erase_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    return ManaVector(compute_units=50, time_ms=50)


def _link_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    return ManaVector(compute_units=40, storage_bytes=256, time_ms=30)


def _audit_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    count = min(service.status()["records"], service.max_scan_records)
    return ManaVector(compute_units=100 + count // 5, time_ms=100 + count // 2)


def _cycle_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    term_count = max(1, len(set(tokenize(str(payload.get("query", ""))))))
    scans = min(service.status()["records"], service.max_scan_records)
    return ManaVector(compute_units=40 + (scans * term_count) // 10, time_ms=120 + scans // 2)


def _export_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    size = min(service.status()["records"], service.max_scan_records) * 512
    return ManaVector(compute_units=50 + size // 256, storage_bytes=size, time_ms=100 + size // 1024)


def spell_inscribe_memory(service: Any, payload: dict[str, Any]) -> Any:
    return service.inscribe_memory(**payload)


def spell_ingest_text_file(service: Any, payload: dict[str, Any]) -> Any:
    return ingest_text_file(service, **payload)


def spell_recall_memory(service: Any, payload: dict[str, Any]) -> Any:
    return service.recall_memory(**payload)


def spell_inspect_memory(service: Any, payload: dict[str, Any]) -> Any:
    return service.inspect_memory(payload["memory_id"])


def spell_revise_memory(service: Any, payload: dict[str, Any]) -> Any:
    return service.revise_memory(**payload)


def spell_erase_memory(service: Any, payload: dict[str, Any]) -> Any:
    return service.erase_memory(**payload)


def spell_link_memories(service: Any, payload: dict[str, Any]) -> Any:
    return service.link_memories(**payload)


def spell_reconcile_contradictions(service: Any, payload: dict[str, Any]) -> Any:
    return service.list_conflicts()


def spell_run_mobius_cycle(service: Any, payload: dict[str, Any]) -> Any:
    return service.run_mobius_cycle(**payload)


def spell_audit_memory(service: Any, payload: dict[str, Any]) -> Any:
    return service.audit_memory()


def spell_export_memory(service: Any, payload: dict[str, Any]) -> Any:
    return service.export_bundle(**payload)


def spell_backup_memory(service: Any, payload: dict[str, Any]) -> Any:
    return service.backup_memory(payload["destination"])


class Spellbook:
    """Closed registry of reviewed operations; no dynamic imports or generated-code execution."""

    def __init__(self, service: Any, budget: ManaBudget | None = None):
        self.service = service
        self.budget = budget or ManaBudget()
        self.permission_ward = PermissionWard()
        self.input_ward = InputWard()
        self.mana_ward = ManaWard(self.budget)
        self._spells: dict[str, SpellDefinition] = {}
        self._register_defaults()

    def register(self, definition: SpellDefinition) -> None:
        if definition.name in self._spells:
            raise ValidationError(f"Spell already registered: {definition.name}")
        if not definition.name.isidentifier():
            raise ValidationError("Spell names must be valid Python identifiers.")
        self._spells[definition.name] = definition

    def get(self, name: str) -> SpellDefinition:
        try:
            return self._spells[name]
        except KeyError:
            raise SpellNotFound(f"Unknown spell: {name}") from None

    def list_spells(self) -> list[dict[str, Any]]:
        return [self._spells[name].public_dict() for name in sorted(self._spells)]

    def invoke(self, name: str, payload: dict[str, Any] | None = None, *, grants: set[str] | None = None) -> Any:
        definition = self.get(name)
        data = payload or {}
        grants = grants or set()
        started = time.perf_counter()
        empty_cost = ManaVector()
        try:
            self.permission_ward.authorize(definition.permission, grants, spell_name=name)
        except PermissionDenied as exc:
            self.service.db.log_mana(name, empty_cost.to_dict(), False, status="denied_permission", error_type=type(exc).__name__)
            raise
        self.input_ward.validate(definition.required_fields, data, spell_name=name)
        estimated = definition.estimate(data, self.service)
        try:
            self.mana_ward.admit(estimated)
        except ManaLimitExceeded as exc:
            self.service.db.log_mana(name, estimated.to_dict(), False, status="denied_mana", error_type=type(exc).__name__)
            raise
        reported_bytes_written = 0
        records_scanned = 0
        try:
            result = definition.handler(self.service, data)
            if isinstance(result, dict):
                records_scanned = int(result.get("records_scanned", 0) or 0)
                if name == "spell_inscribe_memory":
                    reported_bytes_written = len(result.get("record", {}).get("content", "").encode("utf-8"))
                elif name == "spell_ingest_text_file" and result.get("created"):
                    reported_bytes_written = len(result.get("record", {}).get("content", "").encode("utf-8"))
                elif name == "spell_revise_memory" and payload.get("content") is not None:
                    reported_bytes_written = len(str(payload["content"]).encode("utf-8"))
                elif name == "spell_link_memories":
                    reported_bytes_written = len(str(result.get("reason", "")).encode("utf-8"))
                elif name == "spell_export_memory":
                    reported_bytes_written = int(result.get("bytes_written", 0) or 0)
                elif name == "spell_backup_memory":
                    reported_bytes_written = int(result.get("bytes", 0) or 0)
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            self.service.db.log_mana(
                name, estimated.to_dict(), True, elapsed_ms, reported_bytes_written, records_scanned, status="ok"
            )
            return result
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            self.service.db.log_mana(
                name, estimated.to_dict(), True, elapsed_ms, 0, records_scanned,
                status="failed", error_type=type(exc).__name__,
            )
            raise

    def _register_defaults(self) -> None:
        entries = [
            SpellDefinition("spell_inscribe_memory", "1.0", "Create a verbatim memory record with provenance and lifecycle metadata.", "memory.write", ("content",), ("Non-empty content", "Content <= 1,000,000 UTF-8 bytes", "Declared memory type and verification state"), _inscribe_cost, spell_inscribe_memory),
            SpellDefinition("spell_ingest_text_file", "1.0", "Ingest one allow-listed UTF-8 text file without executing it.", "memory.ingest", ("path", "source_label", "relative_path", "scope"), ("Symlinks and secret-like files are refused", "File body is bounded and decoded strictly as UTF-8", "Re-ingestion is idempotent and changed files supersede old records"), _ingest_cost, spell_ingest_text_file),
            SpellDefinition("spell_recall_memory", "1.0", "Retrieve records with transparent lexical relevance scoring.", "memory.read", ("query",), ("Query has searchable terms", "Scan stays within the local record cap"), _recall_cost, spell_recall_memory),
            SpellDefinition("spell_inspect_memory", "1.0", "Inspect the exact current memory record and its provenance.", "memory.read", ("memory_id",), ("Record must exist"), _no_cost, spell_inspect_memory),
            SpellDefinition("spell_revise_memory", "1.0", "Revise a record while preserving a revision snapshot and reason.", "memory.revise", ("memory_id", "reason"), ("Reason is mandatory", "Previous revision is retained"), _revise_cost, spell_revise_memory),
            SpellDefinition("spell_erase_memory", "1.0", "Permanently erase a record and dependent links/revisions.", "memory.erase", ("memory_id", "reason"), ("Explicit delete confirmation is required by the CLI", "Audit trail does not copy erased content"), _erase_cost, spell_erase_memory),
            SpellDefinition("spell_link_memories", "1.0", "Link memories by a declared relation, including explicit contradictions.", "memory.link", ("memory_id", "related_id", "relation"), ("Both records must exist", "Self-links are rejected"), _link_cost, spell_link_memories),
            SpellDefinition("spell_reconcile_contradictions", "1.0", "Report explicit conflicts without silently resolving them.", "memory.read", (), ("Contradictory records remain visible side by side"), _no_cost, spell_reconcile_contradictions),
            SpellDefinition("spell_run_mobius_cycle", "1.0", "Run recall and reverse-orientation revalidation, then persist the next phase.", "memory.read", ("query",), ("Both passes complete before checkpoint commit", "Memory records are never rewritten by a cycle"), _cycle_cost, spell_run_mobius_cycle),
            SpellDefinition("spell_audit_memory", "1.0", "Check hashes, SQLite integrity, review dates, expiry, and conflict links.", "memory.audit", (), ("Audit is read-only except for the operation ledger"), _audit_cost, spell_audit_memory),
            SpellDefinition("spell_export_memory", "1.0", "Export records and links; restricted records are excluded unless explicitly authorized.", "memory.export", ("destination",), ("Output is written atomically", "Restricted records excluded by default"), _export_cost, spell_export_memory),
            SpellDefinition("spell_backup_memory", "1.0", "Create a consistent SQLite backup snapshot.", "memory.export", ("destination",), ("Backup is a separate file", "No network transfer is performed"), _export_cost, spell_backup_memory),
        ]
        for entry in entries:
            self.register(entry)
