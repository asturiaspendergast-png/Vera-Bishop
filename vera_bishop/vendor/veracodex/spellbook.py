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
from .library import CodexLibrary
from .evidence_graph import EvidenceGraph
from .explorer import export_explorer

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


def _codex_create_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    import json
    size = len(str(payload.get("content", "")).encode("utf-8"))
    metadata_size = len(json.dumps(payload.get("custom_metadata") or {}, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    sources = len(payload.get("source_ids", []) or [])
    return ManaVector(compute_units=25 + size // 32 + metadata_size // 32 + 5 * sources, storage_bytes=size + metadata_size + 4096 + 512 * sources, time_ms=80 + size // 512 + metadata_size // 512 + 20 * sources)


def _codex_read_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    return ManaVector(compute_units=20, time_ms=20)


def _codex_index_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    from .text import tokenize
    count = min(service.status()["records"], service.max_scan_records)
    terms = max(1, len(set(tokenize(str(payload.get("query", "")))))) if payload.get("query") else 1
    return ManaVector(compute_units=30 + count * terms // 8, time_ms=60 + count // 2)


def _codex_link_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    return ManaVector(compute_units=35, storage_bytes=512, time_ms=35)


def _codex_compile_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    import json
    size = len(str(payload.get("synthesis", "")).encode("utf-8"))
    claim_size = len(json.dumps(payload.get("claim_map") or [], ensure_ascii=False, sort_keys=True).encode("utf-8"))
    sources = len(payload.get("source_ids", []) or [])
    claims = len(payload.get("claim_map", []) or [])
    return ManaVector(compute_units=40 + size // 32 + claim_size // 32 + 10 * sources + 5 * claims, storage_bytes=size + claim_size + 4096 + 512 * sources, time_ms=100 + size // 512 + claim_size // 512 + 25 * sources)


def _codex_audit_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    count = min(service.status()["records"], service.max_scan_records)
    return ManaVector(compute_units=125 + count // 3, time_ms=125 + count // 2)


def _codex_recommend_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    size = len(str(payload.get("context", "")))
    return ManaVector(compute_units=20 + size // 16, time_ms=20 + size // 64)


def _codex_status_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    return ManaVector(compute_units=25, storage_bytes=4096, time_ms=50)


def _evidence_claim_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    size = len(str(payload.get("statement", "")).encode("utf-8"))
    return ManaVector(compute_units=20 + size // 64, storage_bytes=size + 2048, time_ms=50 + size // 2048)


def _evidence_link_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    return ManaVector(compute_units=30, storage_bytes=256, time_ms=35)


def _evidence_report_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    count = min(service.status()["records"], service.max_scan_records)
    return ManaVector(compute_units=70 + count // 4, time_ms=75 + count // 2)


def _explorer_cost(payload: dict[str, Any], service: Any) -> ManaVector:
    count = min(service.status()["records"], service.max_scan_records)
    return ManaVector(compute_units=75 + count, storage_bytes=min(count, 300) * (4096 if payload.get("include_content") else 2048), time_ms=100 + count)


def spell_create_evidence_claim(service: Any, payload: dict[str, Any]) -> Any:
    return EvidenceGraph(service).create_claim(**payload)


def spell_link_claim_evidence(service: Any, payload: dict[str, Any]) -> Any:
    return EvidenceGraph(service).link_evidence(**payload)


def spell_show_evidence_claim(service: Any, payload: dict[str, Any]) -> Any:
    return EvidenceGraph(service).get_claim(payload["claim_id"])


def spell_list_evidence_claims(service: Any, payload: dict[str, Any]) -> Any:
    return EvidenceGraph(service).list_claims(**payload)


def spell_set_evidence_claim_status(service: Any, payload: dict[str, Any]) -> Any:
    return EvidenceGraph(service).set_status(**payload)


def spell_report_evidence_graph(service: Any, payload: dict[str, Any]) -> Any:
    return EvidenceGraph(service).report(**payload)


def spell_export_codex_explorer(service: Any, payload: dict[str, Any]) -> Any:
    return export_explorer(service, **payload)


def spell_create_codex_artifact(service: Any, payload: dict[str, Any]) -> Any:
    return CodexLibrary(service).create_artifact(**payload)


def spell_retrieve_codex_artifact(service: Any, payload: dict[str, Any]) -> Any:
    return CodexLibrary(service).get_artifact(payload["artifact_id"])


def spell_index_codex_library(service: Any, payload: dict[str, Any]) -> Any:
    return CodexLibrary(service).list_artifacts(**payload)


def spell_link_codex_artifacts(service: Any, payload: dict[str, Any]) -> Any:
    return CodexLibrary(service).link_artifacts(**payload)


def spell_compile_compendium(service: Any, payload: dict[str, Any]) -> Any:
    return CodexLibrary(service).compile_compendium(**payload)


def spell_validate_codex_library(service: Any, payload: dict[str, Any]) -> Any:
    return CodexLibrary(service).audit_catalog()


def spell_describe_codex_catalog(service: Any, payload: dict[str, Any]) -> Any:
    return CodexLibrary(service).catalog()


def spell_recommend_codex_artifact_types(service: Any, payload: dict[str, Any]) -> Any:
    return CodexLibrary(service).recommend_types(**payload)


def spell_revise_codex_artifact(service: Any, payload: dict[str, Any]) -> Any:
    return CodexLibrary(service).revise_artifact(**payload)


def spell_set_codex_artifact_status(service: Any, payload: dict[str, Any]) -> Any:
    return CodexLibrary(service).set_status(**payload)


def spell_build_concordance(service: Any, payload: dict[str, Any]) -> Any:
    return CodexLibrary(service).build_concordance(**payload)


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
                elif name == "spell_export_codex_explorer":
                    reported_bytes_written = int(result.get("bytes_written", 0) or 0)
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
            SpellDefinition("spell_recall_memory", "1.1", "Retrieve records with offline concept-expanded BM25-style relevance scoring and visible query aliases.", "memory.read", ("query",), ("Query has searchable terms", "Scan stays within the local record cap"), _recall_cost, spell_recall_memory),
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
        entries.extend([
            SpellDefinition("spell_create_codex_artifact", "1.0", "Create a typed library artifact with source lineage, policy, and context metadata.", "codex.write", ("artifact_type", "title", "content"), ("Artifact type must be registered", "Source links and parent must resolve", "Artifact body is data and is never executed"), _codex_create_cost, spell_create_codex_artifact),
            SpellDefinition("spell_retrieve_codex_artifact", "1.0", "Retrieve one artifact with its metadata and incoming/outgoing links.", "codex.read", ("artifact_id",), ("Identifier must belong to a typed Codex artifact",), _codex_read_cost, spell_retrieve_codex_artifact),
            SpellDefinition("spell_index_codex_library", "1.1", "List or concept-expanded search artifacts by type, domain, collection, and scope.", "codex.read", (), ("Scan remains within the configured artifact cap", "Search results report matched terms"), _codex_index_cost, spell_index_codex_library),
            SpellDefinition("spell_link_codex_artifacts", "1.0", "Connect two typed artifacts using an explicit relationship.", "codex.link", ("artifact_id", "related_id", "relation"), ("Both endpoints must be library artifacts", "Self-links are rejected"), _codex_link_cost, spell_link_codex_artifacts),
            SpellDefinition("spell_compile_compendium", "1.0", "Create a source-linked synthesis with an optional evidence disposition map.", "codex.compile", ("title", "synthesis", "source_ids"), ("At least one artifact source is required", "Claim references must point to declared sources", "Conflicts are not silently resolved"), _codex_compile_cost, spell_compile_compendium),
            SpellDefinition("spell_validate_codex_library", "1.0", "Audit artifact schemas, parent lineage, source links, memory hashes, and database integrity.", "codex.audit", (), ("Read-only validation; no repairs or deletions are performed"), _codex_audit_cost, spell_validate_codex_library),
            SpellDefinition("spell_describe_codex_catalog", "1.0", "Describe the registered artifact forms and counts, including function and context cues.", "codex.read", (), ("Catalog descriptions are static project contracts; counts reflect this local database"), _codex_index_cost, spell_describe_codex_catalog),
            SpellDefinition("spell_recommend_codex_artifact_types", "1.0", "Recommend a document form from purpose cues with a transparent explanation.", "codex.read", ("context",), ("Routing is deterministic and explainable, not a semantic model"), _codex_recommend_cost, spell_recommend_codex_artifact_types),
            SpellDefinition("spell_revise_codex_artifact", "1.0", "Revise an editable artifact body while retaining the prior snapshot.", "codex.write", ("artifact_id", "reason", "content"), ("Papyrus/reliquary bodies and sealed/archived artifacts are not editable in place"), _revise_cost, spell_revise_codex_artifact),
            SpellDefinition("spell_set_codex_artifact_status", "1.0", "Apply a permitted lifecycle transition while preserving metadata history.", "codex.admin", ("artifact_id", "status", "reason"), ("Only declared lifecycle transitions are allowed", "Metadata snapshot is written before the state change"), _codex_status_cost, spell_set_codex_artifact_status),
            SpellDefinition("spell_build_concordance", "1.0", "Build a transparent title/tag cross-reference report for the current catalog.", "codex.read", (), ("Uses title and tag terms only; not semantic search"), _codex_index_cost, spell_build_concordance),
            SpellDefinition("spell_create_evidence_claim", "1.0", "Create a persistent claim node with an explicit review status and source provenance.", "memory.write", ("statement",), ("Claims begin as hypotheses; status is never inferred from edge counts"), _evidence_claim_cost, spell_create_evidence_claim),
            SpellDefinition("spell_link_claim_evidence", "1.0", "Attach an existing record to a claim as supporting evidence or contradictory evidence.", "memory.link", ("claim_id", "evidence_id", "stance"), ("Both records must exist; evidence links never auto-resolve claim status"), _evidence_link_cost, spell_link_claim_evidence),
            SpellDefinition("spell_show_evidence_claim", "1.0", "Inspect a claim and its support/contradiction graph, including linked record provenance.", "memory.read", ("claim_id",), ("Claim must be registered in the evidence graph"), _no_cost, spell_show_evidence_claim),
            SpellDefinition("spell_list_evidence_claims", "1.0", "List registered evidence claims by scope with explicit statuses.", "memory.read", (), ("Listing is bounded and status is user-managed"), _evidence_report_cost, spell_list_evidence_claims),
            SpellDefinition("spell_set_evidence_claim_status", "1.0", "Change a claim status with a revision snapshot and mandatory rationale.", "memory.revise", ("claim_id", "status", "reason"), ("Only declared states are allowed; previous metadata snapshot is preserved"), _evidence_link_cost, spell_set_evidence_claim_status),
            SpellDefinition("spell_report_evidence_graph", "1.0", "Summarize explicit claim statuses and support/contradiction coverage.", "memory.audit", (), ("Evidence counts are descriptive, not a truth score"), _evidence_report_cost, spell_report_evidence_graph),
            SpellDefinition("spell_export_codex_explorer", "1.0", "Create a self-contained offline HTML graph with privacy filters and no external assets.", "codex.export", ("destination",), ("Private/restricted data is excluded by default; content is opt-in"), _explorer_cost, spell_export_codex_explorer),
        ])
        for entry in entries:
            self.register(entry)
