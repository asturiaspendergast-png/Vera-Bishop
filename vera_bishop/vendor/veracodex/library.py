"""Typed magical-library artifacts layered over Vera Codex memory records.

The vocabulary is intentionally imaginative; every artifact form has an explicit,
inspectable software role. Artifact bodies remain data and are never executed.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Iterable

from .domain import LinkRelation, MemoryRecord, utc_now
from .errors import MemoryNotFound, ScanLimitExceeded, ValidationError
from .text import content_digest, tokenize

ARTIFACT_SCHEMA_VERSION = 1
VALID_STATUSES = {"draft", "active", "review", "sealed", "deprecated", "archived"}
STATUS_TRANSITIONS = {
    "draft": {"active", "review", "archived"},
    "active": {"review", "sealed", "deprecated", "archived"},
    "review": {"active", "sealed", "deprecated", "archived"},
    "sealed": {"archived"},
    "deprecated": {"archived"},
    "archived": set(),
}


@dataclass(frozen=True, slots=True)
class ArtifactSpec:
    artifact_type: str
    label: str
    purpose: str
    default_memory_kind: str
    content_policy: str
    default_sensitivity: str = "local"
    cues: tuple[str, ...] = ()
    can_contain_children: bool = True
    source_required: bool = False
    notes: str = ""

    def public_dict(self, count: int = 0) -> dict[str, Any]:
        return {
            "artifact_type": self.artifact_type,
            "label": self.label,
            "purpose": self.purpose,
            "default_memory_kind": self.default_memory_kind,
            "content_policy": self.content_policy,
            "default_sensitivity": self.default_sensitivity,
            "cues": list(self.cues),
            "can_contain_children": self.can_contain_children,
            "source_required": self.source_required,
            "notes": self.notes,
            "artifact_count": count,
        }


# Context cues are transparent routing hints, not a trained classifier.
_SPECS = [
    ArtifactSpec("codex", "Codex", "Root catalog for collections, capability declarations, and controlled vocabulary.", "project", "versioned", cues=("master catalog", "capability registry", "system index", "library architecture", "versioned registry")),
    ArtifactSpec("spellbook", "Spellbook", "Versioned index of callable operations, their permissions, contracts, and results.", "procedural", "versioned", cues=("operation registry", "spell function", "callable operations", "permissions and inputs", "capability list")),
    ArtifactSpec("grimoire", "Grimoire", "Operational procedures, repeatable workflows, and reviewed runbooks.", "procedural", "versioned", cues=("procedure", "workflow", "runbook", "how to", "step by step")),
    ArtifactSpec("tome", "Tome", "Long-form curated knowledge, a project handbook, or a substantial reference chapter.", "semantic", "versioned", cues=("long form", "handbook", "deep explanation", "reference chapter", "comprehensive guide")),
    ArtifactSpec("scroll", "Scroll", "A concise note, prompt, reminder, or short-lived task instruction.", "working", "revisable", cues=("quick note", "reminder", "short instruction", "temporary note", "next step"), can_contain_children=False),
    ArtifactSpec("papyrus", "Papyrus", "A source-preserving capture whose body is kept verbatim and is not edited in place.", "source", "immutable_body", cues=("verbatim source", "original document", "source capture", "raw transcript", "preserve exact wording"), can_contain_children=False, notes="Create a new artifact for an amended capture; preserve the original."),
    ArtifactSpec("compendium", "Compendium", "A synthesis or comparative reference that links each source and leaves disagreement visible.", "semantic", "versioned", cues=("synthesize sources", "compare sources", "cross-source summary", "evidence synthesis", "compare methods"), source_required=True, notes="The library stores the synthesis and its lineage; it does not invent or choose a winning claim."),
    ArtifactSpec("bestiary", "Bestiary", "Profiles for entities: people, characters, agents, devices, software components, or concepts.", "semantic", "versioned", cues=("character profile", "entity profile", "agent capabilities", "device profile", "entity catalog")),
    ArtifactSpec("atlas", "Atlas", "A navigable model of relationships, spaces, topics, dependencies, or system topology.", "spatial", "versioned", cues=("relationship map", "dependency graph", "topology", "spatial map", "knowledge graph")),
    ArtifactSpec("ledger", "Ledger", "A traceable record of resource estimates, transactions, approvals, or accounting events.", "episodic", "append_only", cues=("resource usage", "mana usage", "transaction log", "approval record", "accounting"), can_contain_children=False),
    ArtifactSpec("chronicle", "Chronicle", "An ordered timeline of decisions, changes, events, milestones, and cycle outcomes.", "episodic", "append_only", cues=("timeline", "history of changes", "decision history", "event sequence", "cycle history")),
    ArtifactSpec("index", "Index", "A navigation-oriented entry list mapping subjects and aliases to artifact identifiers.", "semantic", "versioned", cues=("table of contents", "navigation index", "find by term", "subject index", "lookup list")),
    ArtifactSpec("glossary", "Glossary", "A curated set of terms with concise definitions, usage notes, and cross-references.", "semantic", "versioned", cues=("define terms", "terminology", "technical definitions", "vocabulary list", "key terms")),
    ArtifactSpec("lexicon", "Lexicon", "A richer language or syntax reference containing forms, variants, grammar, and token meaning.", "semantic", "versioned", cues=("syntax reference", "language forms", "word variants", "command vocabulary", "grammar")),
    ArtifactSpec("folio", "Folio", "One bounded reference sheet, card, concept entry, or self-contained topic unit.", "semantic", "revisable", cues=("single reference sheet", "one concept", "quick reference card", "one-page topic", "compact reference"), can_contain_children=False),
    ArtifactSpec("palimpsest", "Palimpsest", "A contextual account of successive versions while keeping prior snapshots preserved by the revision ledger.", "source", "append_only", cues=("version history", "previous drafts", "historical versions", "revision trail", "superseded record")),
    ArtifactSpec("blueprint", "Blueprint", "An architecture, design specification, interface contract, or implementation plan.", "project", "versioned", cues=("architecture", "implementation plan", "system design", "interface contract", "technical specification")),
    ArtifactSpec("field_journal", "Field Journal", "Time-stamped observations and contextual notes from exploration or use.", "episodic", "append_only", cues=("field observation", "observation log", "contextual notes", "usage diary", "exploration notes")),
    ArtifactSpec("reliquary", "Reliquary", "A protected evidence container for sensitive or high-value source material.", "source", "sealed", default_sensitivity="restricted", cues=("protected evidence", "sensitive source", "sealed archive", "high-value record", "restricted material"), can_contain_children=False, notes="Restricted records are excluded from default exports."),
    ArtifactSpec("tablet", "Tablet", "A structured contract or schema describing fields, types, invariants, and validation rules.", "procedural", "versioned", cues=("schema", "data contract", "typed fields", "validation rules", "invariants")),
    ArtifactSpec("rune", "Rune", "A compact typed declaration or machine-readable setting; never executable by itself.", "procedural", "versioned", cues=("typed declaration", "configuration field", "machine-readable setting", "constant", "declarative rule"), can_contain_children=False),
    ArtifactSpec("enchantment", "Enchantment", "A versioned modifier or policy applied to a capability, object, or workflow.", "procedural", "versioned", cues=("modifier", "policy overlay", "configuration modifier", "tuning rule", "apply a policy"), can_contain_children=False),
    ArtifactSpec("familiar", "Familiar", "A bounded helper-agent or task-process profile with explicit scope and limitations.", "procedural", "versioned", cues=("helper agent", "task-specific process", "limited assistant", "delegated task", "agent scope")),
    ArtifactSpec("construct", "Construct", "A device, avatar, robot, or controllable software entity specification.", "project", "versioned", cues=("robot design", "avatar specification", "device controller", "sensor actuator", "embodiment")),
    ArtifactSpec("quest_journal", "Quest Journal", "A task ledger of goals, milestones, blockers, evidence, decisions, and outcomes.", "project", "append_only", cues=("task goals", "milestones", "blockers", "project tracker", "quest progress")),
    ArtifactSpec("observatory", "Observatory", "A metrics and evaluation report that records measurements, methods, and limitations.", "episodic", "versioned", cues=("metrics", "measurement", "benchmark results", "evaluation report", "observed trend")),
    ArtifactSpec("almanac", "Almanac", "A dated reference for recurring cycles, schedules, release dates, or time-dependent information.", "semantic", "versioned", cues=("calendar reference", "recurring schedule", "dated facts", "release calendar", "cycle dates")),
    ArtifactSpec("concordance", "Concordance", "A cross-reference work mapping repeated terms, claims, and related artifacts.", "semantic", "versioned", cues=("cross reference", "related passages", "shared terms", "claim references", "concordance")),
    ArtifactSpec("lab_notebook", "Lab Notebook", "Hypotheses, protocols, test runs, raw measurements, and results separated from interpretation.", "episodic", "append_only", cues=("hypothesis", "experiment", "protocol", "test result", "research measurement")),
    ArtifactSpec("epistle", "Epistle", "A communication, decision message, or correspondence record with sender and recipient context.", "episodic", "append_only", cues=("correspondence", "message history", "decision memo", "sender and recipient", "communication record"), can_contain_children=False),
    ArtifactSpec("archive", "Archive", "A closed collection entry for material retained for traceability rather than active editing.", "source", "sealed", cues=("archived material", "retired documentation", "closed collection", "historical record")),
    ArtifactSpec("artificer", "Artificer", "A tool-engineering plan for assembly, inspection, maintenance, repair preconditions, and post-repair checks.", "procedural", "versioned", cues=("tool assembly", "tool inspection", "repair procedure", "maintenance plan", "repair preconditions")),
    ArtifactSpec("alchemy_recipe", "Alchemy Recipe", "A constrained transformation contract with explicit inputs, costs, constraints, expected outputs, and validation tests.", "procedural", "versioned", cues=("transformation recipe", "input and output contract", "conservation constraint", "transformation cost", "testable outcome"), notes="The recipe describes a transformation; the library never executes it."),
    ArtifactSpec("ward", "Ward", "A declaration of permissions, boundaries, retention rules, or safety constraints.", "procedural", "versioned", cues=("permission boundary", "safety constraint", "retention policy", "access rule", "guardrail")),
    ArtifactSpec("realm", "Realm", "An isolated workspace or simulation manifest that defines scope, state boundaries, and permitted interaction.", "project", "versioned", cues=("isolated workspace", "simulation environment", "sandbox scope", "virtual world", "environment manifest")),
    ArtifactSpec("portal", "Portal", "A connector or integration declaration describing interfaces, data scope, required permissions, and failure modes.", "procedural", "versioned", cues=("integration connector", "API endpoint", "adapter interface", "data synchronization", "external service"), notes="A portal declaration is documentation/configuration; it does not open a network connection."),
    ArtifactSpec("spell", "Spell", "A capability-operation specification including inputs, preconditions, permissions, budget, and result contract.", "procedural", "versioned", cues=("operation specification", "function contract", "preconditions", "permission check", "resource estimate"), can_contain_children=False),
]

ARTIFACT_SPECS: dict[str, ArtifactSpec] = {spec.artifact_type: spec for spec in _SPECS}


def artifact_types() -> list[str]:
    return sorted(ARTIFACT_SPECS)


def _safe_text(value: Any, field_name: str, *, maximum: int = 512, required: bool = True) -> str:
    text = str(value if value is not None else "").strip()
    if required and not text:
        raise ValidationError(f"{field_name} must not be empty.")
    if len(text) > maximum:
        raise ValidationError(f"{field_name} must be at most {maximum} characters.")
    return text


def _unique_strings(values: Iterable[str] | None, *, limit: int = 128) -> list[str]:
    if isinstance(values, str):
        values = [values]
    out: list[str] = []
    seen: set[str] = set()
    for value in values or []:
        item = str(value).strip()
        if not item:
            continue
        if len(item) > 2048:
            raise ValidationError("Artifact tags and references must be at most 2048 characters.")
        folded = item.casefold()
        if folded not in seen:
            out.append(item)
            seen.add(folded)
    if len(out) > limit:
        raise ValidationError(f"At most {limit} values are allowed.")
    return out


def _title_tags(title: str) -> list[str]:
    tokens = list(dict.fromkeys(tokenize(title)))
    return [f"title:{token}" for token in tokens[:32]]


def _validate_contract_metadata(artifact_type: str, value: dict[str, Any]) -> None:
    """Enforce structured fields for artifact forms whose purpose depends on them."""
    text_fields = {
        "spell": ("permission", "result_contract"),
        "enchantment": ("target", "modifier"),
        "portal": ("interface", "data_scope"),
        "ward": ("failure_policy",),
        "realm": ("isolation_boundary",),
    }
    list_fields = {
        "spell": ("inputs", "preconditions"),
        "rune": ("constraints",),
        "familiar": ("responsibilities", "permissions", "limits"),
        "construct": ("capabilities", "sensors", "actuators"),
        "artificer": ("tools", "inspection_checks", "repair_preconditions"),
        "alchemy_recipe": ("inputs", "constraints", "expected_outputs", "validation_tests"),
        "portal": ("required_permissions", "failure_modes"),
        "ward": ("permissions", "constraints"),
        "realm": ("allowed_interactions",),
    }
    object_fields = {
        "spell": ("mana_estimate",),
        "enchantment": ("parameters",),
        "alchemy_recipe": ("costs",),
    }
    if artifact_type == "rune":
        for key in ("name", "value_type"):
            if not isinstance(value.get(key), str) or not value[key].strip():
                raise ValidationError(f"Rune custom_metadata.{key} must be a non-empty string.")
        allowed_types = {"string", "integer", "number", "boolean", "object", "array", "null"}
        declared = value["value_type"]
        if declared not in allowed_types:
            raise ValidationError(f"Rune value_type must be one of: {', '.join(sorted(allowed_types))}.")
        raw = value.get("value", object())
        matches = {
            "string": isinstance(raw, str),
            "integer": isinstance(raw, int) and not isinstance(raw, bool),
            "number": isinstance(raw, (int, float)) and not isinstance(raw, bool),
            "boolean": isinstance(raw, bool),
            "object": isinstance(raw, dict),
            "array": isinstance(raw, list),
            "null": raw is None,
        }
        if "value" not in value or not matches[declared]:
            raise ValidationError(f"Rune value must match its declared value_type {declared!r}.")
    for key in text_fields.get(artifact_type, ()):
        if not isinstance(value.get(key), str) or not value[key].strip():
            raise ValidationError(f"{artifact_type} custom_metadata.{key} must be a non-empty string.")
    for key in list_fields.get(artifact_type, ()):
        entries = value.get(key)
        if not isinstance(entries, list):
            raise ValidationError(f"{artifact_type} custom_metadata.{key} must be a list.")
        if artifact_type == "alchemy_recipe" and not entries:
            raise ValidationError(f"Alchemy Recipe custom_metadata.{key} must not be empty.")
        if any(not isinstance(item, str) or not item.strip() for item in entries):
            raise ValidationError(f"{artifact_type} custom_metadata.{key} entries must be non-empty strings.")
    for key in object_fields.get(artifact_type, ()):
        mapping = value.get(key)
        if not isinstance(mapping, dict):
            raise ValidationError(f"{artifact_type} custom_metadata.{key} must be an object.")
    if artifact_type in {"spell", "alchemy_recipe"}:
        budget_key = "mana_estimate" if artifact_type == "spell" else "costs"
        budget = value[budget_key]
        dimensions = {"compute_units", "storage_bytes", "time_ms", "network_bytes"}
        missing = dimensions - set(budget)
        if missing:
            raise ValidationError(f"{artifact_type} {budget_key} is missing dimensions: {', '.join(sorted(missing))}.")
        for key in dimensions:
            amount = budget[key]
            if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
                raise ValidationError(f"{artifact_type} {budget_key}.{key} must be a non-negative integer.")


class CodexLibrary:
    """Typed artifact library backed by the existing provenance-aware memory store."""

    def __init__(self, memory_service: Any):
        self.service = memory_service

    def _config(self, record: dict[str, Any]) -> dict[str, Any] | None:
        metadata = record.get("metadata") or {}
        config = metadata.get("codex_artifact") if isinstance(metadata, dict) else None
        return config if isinstance(config, dict) else None

    def _load_artifact_records(self, *, include_invalid: bool = False) -> list[MemoryRecord]:
        with self.service.db.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM memories WHERE metadata_json LIKE '%\"codex_artifact\"%' "
                "ORDER BY created_at ASC, memory_id ASC LIMIT ?",
                (self.service.max_scan_records + 1,),
            ).fetchall()
        if len(rows) > self.service.max_scan_records:
            raise ScanLimitExceeded(
                f"Codex catalog contains more than the configured {self.service.max_scan_records} artifact scan limit. "
                "Narrow the scope or raise the local scan limit."
            )
        records: list[MemoryRecord] = []
        for row in rows:
            record = self.service.record_from_row(row)
            metadata = record.metadata if isinstance(record.metadata, dict) else {}
            config = metadata.get("codex_artifact")
            if isinstance(config, dict) and (include_invalid or config.get("schema_version") == ARTIFACT_SCHEMA_VERSION):
                records.append(record)
            elif include_invalid and '"codex_artifact"' in row["metadata_json"]:
                # Keep malformed artifact candidates visible to the audit instead of hiding them.
                records.append(record)
        return records

    def _require_artifact(self, artifact_id: str) -> dict[str, Any]:
        record = self.service.inspect_memory(artifact_id)
        config = self._config(record)
        if config is None:
            raise ValidationError(f"Record {artifact_id!r} is not a Codex library artifact.")
        if config.get("schema_version") != ARTIFACT_SCHEMA_VERSION:
            raise ValidationError(f"Artifact {artifact_id!r} uses unsupported schema version {config.get('schema_version')!r}.")
        artifact_type = config.get("artifact_type")
        if artifact_type not in ARTIFACT_SPECS:
            raise ValidationError(f"Artifact {artifact_id!r} has an unknown artifact type {artifact_type!r}.")
        return record

    def catalog(self) -> dict[str, Any]:
        records = self._load_artifact_records()
        counts: dict[str, int] = {name: 0 for name in ARTIFACT_SPECS}
        for record in records:
            config = record.metadata["codex_artifact"]
            kind = config.get("artifact_type")
            if kind in counts:
                counts[kind] += 1
        return {
            "catalog": "Vera Bishop Magical Codex",
            "artifact_schema_version": ARTIFACT_SCHEMA_VERSION,
            "artifact_type_count": len(ARTIFACT_SPECS),
            "artifact_count": len(records),
            "types": [ARTIFACT_SPECS[name].public_dict(counts[name]) for name in sorted(ARTIFACT_SPECS)],
            "routing_note": "Context recommendations use deterministic keyword cues; they are explainable hints, not model-generated certainty.",
        }

    def create_artifact(
        self,
        *,
        artifact_type: str,
        title: str,
        content: str,
        domain: str = "general",
        collection: str = "default",
        scope: str = "default",
        source: str = "user-authored",
        source_ids: Iterable[str] | None = None,
        parent_id: str | None = None,
        tags: Iterable[str] | None = None,
        verification: str = "unverified",
        sensitivity: str | None = None,
        confidence: float = 0.5,
        review_at: str | None = None,
        expires_at: str | None = None,
        custom_metadata: dict[str, Any] | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        artifact_type = _safe_text(artifact_type, "artifact_type", maximum=64).casefold()
        spec = ARTIFACT_SPECS.get(artifact_type)
        if spec is None:
            raise ValidationError(f"Unknown artifact type {artifact_type!r}. Choose one of: {', '.join(artifact_types())}.")
        title = _safe_text(title, "title", maximum=512)
        if not isinstance(content, str) or not content.strip():
            raise ValidationError("Artifact content must be a non-empty string.")
        if len(content.encode("utf-8")) > 1_000_000:
            raise ValidationError("Artifact content exceeds 1,000,000 UTF-8 bytes.")
        domain = _safe_text(domain, "domain", maximum=128)
        collection = _safe_text(collection, "collection", maximum=256)
        scope = _safe_text(scope, "scope", maximum=256)
        source = _safe_text(source, "source", maximum=4096)
        source_ids_list = _unique_strings(source_ids, limit=64)
        if spec.source_required and not source_ids_list:
            raise ValidationError(f"{spec.label} requires at least one source artifact ID.")
        if parent_id:
            parent_id = _safe_text(parent_id, "parent_id", maximum=128)
            parent_record = self._require_artifact(parent_id)
            parent_config = self._config(parent_record) or {}
            parent_spec = ARTIFACT_SPECS[parent_config["artifact_type"]]
            if not parent_spec.can_contain_children:
                raise ValidationError(f"A {parent_spec.label} is a leaf artifact and cannot contain child artifacts.")
        source_records: list[dict[str, Any]] = []
        for source_id in source_ids_list:
            source_record = self._require_artifact(source_id)
            source_records.append(source_record)
        if parent_id and parent_id in source_ids_list:
            raise ValidationError("The parent artifact must not also appear in source_ids.")

        chosen_status = status or ("sealed" if spec.content_policy == "sealed" else "active")
        if chosen_status not in VALID_STATUSES:
            raise ValidationError(f"Invalid status {chosen_status!r}. Choose: {', '.join(sorted(VALID_STATUSES))}.")
        if spec.content_policy == "sealed":
            if chosen_status != "sealed":
                raise ValidationError(f"{spec.label} artifacts must begin sealed.")
        elif chosen_status not in {"draft", "active"}:
            raise ValidationError("New non-sealed artifacts must begin in draft or active status; use a lifecycle transition for later states.")

        from .domain import MemoryKind, Sensitivity, VerificationState
        memory_kind = spec.default_memory_kind
        sensitivity_value = sensitivity or spec.default_sensitivity
        # Validate enum-like inputs before calling the underlying service.
        if memory_kind not in {entry.value for entry in MemoryKind}:
            raise ValidationError(f"Invalid default memory kind for {artifact_type}: {memory_kind}")
        if sensitivity_value not in {entry.value for entry in Sensitivity}:
            raise ValidationError(f"Invalid sensitivity {sensitivity_value!r}.")
        if verification not in {entry.value for entry in VerificationState}:
            raise ValidationError(f"Invalid verification state {verification!r}.")
        if custom_metadata is not None and not isinstance(custom_metadata, dict):
            raise ValidationError("custom_metadata must be a JSON object.")
        custom_metadata = custom_metadata or {}
        _validate_contract_metadata(artifact_type, custom_metadata)
        source_map = [
            {
                "artifact_id": record["memory_id"],
                "title": (self._config(record) or {}).get("title", "Untitled"),
                "artifact_type": (self._config(record) or {}).get("artifact_type", "unknown"),
                "content_hash": record["content_hash"],
                "verification": record["verification"],
            }
            for record in source_records
        ]
        config = {
            "schema_version": ARTIFACT_SCHEMA_VERSION,
            "artifact_type": artifact_type,
            "title": title,
            "domain": domain,
            "collection": collection,
            "status": chosen_status,
            "edition": 1,
            "parent_id": parent_id,
            "source_ids": source_ids_list,
            "source_map": source_map,
            "content_policy": spec.content_policy,
            "functional_role": spec.purpose,
            "created_semantics": "source_preserving" if spec.content_policy == "immutable_body" else "typed_artifact",
        }
        metadata = {"codex_artifact": config, "custom": custom_metadata}
        tags_final = _unique_strings(
            ["codex", f"artifact:{artifact_type}", f"domain:{domain}", f"collection:{collection}", *_title_tags(title), *(tags or [])],
            limit=128,
        )
        created = self.service.inscribe_memory(
            content=content,
            kind=memory_kind,
            source=source,
            evidence_refs=source_ids_list,
            verification=verification,
            scope=scope,
            sensitivity=sensitivity_value,
            confidence=confidence,
            tags=tags_final,
            review_at=review_at,
            expires_at=expires_at,
            metadata=metadata,
        )
        artifact_id = created["record"]["memory_id"]
        try:
            if parent_id:
                self.service.link_memories(
                    memory_id=artifact_id, related_id=parent_id, relation=LinkRelation.RELATED_TO.value,
                    reason=f"Codex parent membership: {artifact_type}",
                )
            for source_id in source_ids_list:
                self.service.link_memories(
                    memory_id=artifact_id, related_id=source_id, relation=LinkRelation.DERIVED_FROM.value,
                    reason=f"Source lineage for {artifact_type}: {title}",
                )
        except Exception:
            # The source record remains visible if linking fails; catalog audit reports dangling lineage metadata.
            raise
        return {"created": True, "artifact": self.get_artifact(artifact_id)}

    def get_artifact(self, artifact_id: str) -> dict[str, Any]:
        record = self._require_artifact(artifact_id)
        config = self._config(record) or {}
        with self.service.db.connect() as connection:
            rows = connection.execute(
                "SELECT memory_id, related_id, relation, reason, created_at FROM memory_links "
                "WHERE memory_id = ? OR related_id = ? ORDER BY created_at, memory_id, related_id",
                (artifact_id, artifact_id),
            ).fetchall()
        links = []
        for row in rows:
            other_id = row["related_id"] if row["memory_id"] == artifact_id else row["memory_id"]
            relation_record = self.service.inspect_memory(other_id)
            relation_config = self._config(relation_record) or {}
            links.append({
                "artifact_id": other_id,
                "title": relation_config.get("title", "Non-artifact memory"),
                "artifact_type": relation_config.get("artifact_type"),
                "relation": row["relation"],
                "direction": "outgoing" if row["memory_id"] == artifact_id else "incoming",
                "reason": row["reason"],
                "created_at": row["created_at"],
            })
        return {
            "artifact_id": artifact_id,
            "artifact_type": config["artifact_type"],
            "label": ARTIFACT_SPECS[config["artifact_type"]].label,
            "title": config["title"],
            "purpose": config["functional_role"],
            "artifact": config,
            "record": record,
            "custom_metadata": (record.get("metadata") or {}).get("custom", {}),
            "links": links,
        }

    def list_artifacts(
        self, *, artifact_type: str | None = None, domain: str | None = None, collection: str | None = None,
        scope: str | None = None, query: str | None = None, limit: int = 25,
    ) -> dict[str, Any]:
        if artifact_type is not None and artifact_type not in ARTIFACT_SPECS:
            raise ValidationError(f"Unknown artifact type {artifact_type!r}.")
        if query is not None and not query.strip():
            raise ValidationError("query must not be blank when supplied.")
        limit = max(1, min(int(limit), 100))
        records = self._load_artifact_records()
        selected: list[MemoryRecord] = []
        for record in records:
            config = record.metadata["codex_artifact"]
            if artifact_type and config.get("artifact_type") != artifact_type:
                continue
            if domain and config.get("domain") != domain:
                continue
            if collection and config.get("collection") != collection:
                continue
            if scope and record.scope != scope:
                continue
            selected.append(record)
        scored: dict[str, float] = {}
        matched_terms: dict[str, list[str]] = {}
        expanded_terms: dict[str, list[str]] = {}
        if query:
            hits = self.service.retriever.search(selected, query, limit=limit, orientation="forward")
            selected_by_id = {r.memory_id: r for r in selected}
            selected = [selected_by_id[hit.record.memory_id] for hit in hits]
            scored = {hit.record.memory_id: round(hit.score, 6) for hit in hits}
            matched_terms = {hit.record.memory_id: list(hit.matched_terms) for hit in hits}
            expanded_terms = {hit.record.memory_id: list(hit.expanded_terms) for hit in hits}
        else:
            selected.sort(key=lambda r: (r.created_at, r.memory_id), reverse=True)
            selected = selected[:limit]
        return {
            "query": query,
            "filters": {"artifact_type": artifact_type, "domain": domain, "collection": collection, "scope": scope},
            "artifact_count": len(selected),
            "records_scanned": len(records),
            "results": [
                {
                    "artifact_id": record.memory_id,
                    "artifact_type": record.metadata["codex_artifact"]["artifact_type"],
                    "title": record.metadata["codex_artifact"]["title"],
                    "domain": record.metadata["codex_artifact"]["domain"],
                    "collection": record.metadata["codex_artifact"]["collection"],
                    "status": record.metadata["codex_artifact"]["status"],
                    "scope": record.scope,
                    "revision": record.revision,
                    "created_at": record.created_at,
                    "updated_at": record.updated_at,
                    "content_hash": record.content_hash,
                    **({"score": scored[record.memory_id], "matched_terms": matched_terms[record.memory_id], "expanded_terms": expanded_terms[record.memory_id]} if query else {}),
                }
                for record in selected
            ],
            "retrieval_mode": "offline concept-expanded BM25-style ranking; artifact titles are indexed as tags; no embedding model",
            "query_expansion": self.service.retriever.expand_query(query) if query else None,
        }

    def revise_artifact(self, *, artifact_id: str, reason: str, content: str) -> dict[str, Any]:
        reason = _safe_text(reason, "reason", maximum=2048)
        if not isinstance(content, str) or not content.strip():
            raise ValidationError("Revised artifact content must be non-empty.")
        if len(content.encode("utf-8")) > 1_000_000:
            raise ValidationError("Revised artifact content exceeds 1,000,000 UTF-8 bytes.")
        record = self._require_artifact(artifact_id)
        config = self._config(record) or {}
        policy = config.get("content_policy")
        if policy in {"immutable_body", "append_only", "sealed"}:
            raise ValidationError(f"A {config['artifact_type']} has content policy {policy!r}; create a new artifact instead of editing its body.")
        if config.get("status") in {"sealed", "archived"}:
            raise ValidationError(f"Artifact status {config['status']!r} prohibits body revisions.")
        with self.service.db.transaction() as connection:
            row = connection.execute("SELECT * FROM memories WHERE memory_id = ?", (artifact_id,)).fetchone()
            if row is None:
                raise MemoryNotFound(f"Memory not found: {artifact_id}")
            old = self.service.record_from_row(row)
            old_metadata = dict(old.metadata or {})
            cfg = dict(old_metadata.get("codex_artifact") or {})
            cfg["edition"] = int(cfg.get("edition", 1)) + 1
            cfg["last_body_revision_at"] = utc_now()
            old_metadata["codex_artifact"] = cfg
            metadata_json = json.dumps(old_metadata, ensure_ascii=False, sort_keys=True, allow_nan=False)
            if len(metadata_json.encode("utf-8")) > 65536:
                raise ValidationError("Artifact metadata exceeds 64 KiB.")
            snapshot = json.dumps(old.to_dict(), ensure_ascii=False, sort_keys=True)
            now = utc_now()
            connection.execute(
                "INSERT INTO memory_revisions(memory_id, revision_number, snapshot_json, reason, created_at) VALUES(?, ?, ?, ?, ?)",
                (artifact_id, old.revision, snapshot, reason, now),
            )
            connection.execute(
                "UPDATE memories SET content = ?, content_hash = ?, updated_at = ?, metadata_json = ?, revision = ? WHERE memory_id = ?",
                (content, content_digest(content), now, metadata_json, old.revision + 1, artifact_id),
            )
            self.service.db.append_audit(connection, "codex.artifact_body_revised", artifact_id, {
                "revision": old.revision + 1, "edition": cfg["edition"], "reason": reason,
                "content_bytes": len(content.encode("utf-8")), "content_copied": False,
            })
        return {"revised": True, "artifact": self.get_artifact(artifact_id)}

    def set_status(self, *, artifact_id: str, status: str, reason: str) -> dict[str, Any]:
        status = _safe_text(status, "status", maximum=32).casefold()
        reason = _safe_text(reason, "reason", maximum=2048)
        if status not in VALID_STATUSES:
            raise ValidationError(f"Unknown status {status!r}. Choose: {', '.join(sorted(VALID_STATUSES))}.")
        record = self._require_artifact(artifact_id)
        metadata = record.get("metadata") or {}
        cfg = dict(metadata.get("codex_artifact") or {})
        previous = cfg.get("status", "draft")
        if status == previous:
            return {"updated": False, "reason": "status_unchanged", "artifact": self.get_artifact(artifact_id)}
        if status not in STATUS_TRANSITIONS.get(previous, set()):
            raise ValidationError(f"Invalid artifact status transition: {previous} -> {status}.")
        cfg["status"] = status
        cfg["status_changed_at"] = utc_now()
        cfg["status_reason"] = reason
        metadata["codex_artifact"] = cfg
        self._write_metadata_revision(artifact_id, metadata, reason=reason)
        return {"updated": True, "previous_status": previous, "status": status, "artifact": self.get_artifact(artifact_id)}

    def _write_metadata_revision(self, artifact_id: str, metadata: dict[str, Any], *, reason: str) -> None:
        metadata_json = json.dumps(metadata, ensure_ascii=False, sort_keys=True, allow_nan=False)
        if len(metadata_json.encode("utf-8")) > 65536:
            raise ValidationError("Artifact metadata exceeds 64 KiB.")
        with self.service.db.transaction() as connection:
            row = connection.execute("SELECT * FROM memories WHERE memory_id = ?", (artifact_id,)).fetchone()
            if row is None:
                raise MemoryNotFound(f"Memory not found: {artifact_id}")
            old = self.service.record_from_row(row)
            snapshot = json.dumps(old.to_dict(), ensure_ascii=False, sort_keys=True)
            now = utc_now()
            connection.execute(
                "INSERT INTO memory_revisions(memory_id, revision_number, snapshot_json, reason, created_at) VALUES(?, ?, ?, ?, ?)",
                (artifact_id, old.revision, snapshot, reason, now),
            )
            connection.execute(
                "UPDATE memories SET metadata_json = ?, updated_at = ?, revision = ? WHERE memory_id = ?",
                (metadata_json, now, old.revision + 1, artifact_id),
            )
            self.service.db.append_audit(connection, "codex.artifact_metadata_revised", artifact_id, {
                "revision": old.revision + 1, "reason": reason, "content_copied": False,
            })

    def link_artifacts(self, *, artifact_id: str, related_id: str, relation: str = "related_to", reason: str = "") -> dict[str, Any]:
        self._require_artifact(artifact_id)
        self._require_artifact(related_id)
        result = self.service.link_memories(memory_id=artifact_id, related_id=related_id, relation=relation, reason=reason)
        return {"linked": True, **result}

    def compile_compendium(
        self, *, title: str, synthesis: str, source_ids: Iterable[str], domain: str = "research",
        collection: str = "compendia", scope: str = "default", claim_map: list[dict[str, Any]] | None = None,
        tags: Iterable[str] | None = None,
    ) -> dict[str, Any]:
        sources = _unique_strings(source_ids, limit=64)
        if not sources:
            raise ValidationError("A compendium must cite at least one source artifact.")
        allowed_source_ids = set(sources)
        normalized_claims = []
        for index, claim in enumerate(claim_map or []):
            if not isinstance(claim, dict):
                raise ValidationError(f"claim_map[{index}] must be an object.")
            statement = _safe_text(claim.get("claim"), f"claim_map[{index}].claim", maximum=4096)
            disposition = str(claim.get("disposition", "unresolved"))
            if disposition not in {"supported", "contested", "inferred", "unresolved", "rejected"}:
                raise ValidationError(f"Invalid claim disposition: {disposition!r}.")
            supporting = _unique_strings(claim.get("supporting_ids", []), limit=64)
            contradicting = _unique_strings(claim.get("contradicting_ids", []), limit=64)
            if not set(supporting + contradicting).issubset(allowed_source_ids):
                raise ValidationError("Every claim reference must belong to the compendium's source_ids.")
            normalized_claims.append({
                "claim": statement, "disposition": disposition,
                "supporting_ids": supporting, "contradicting_ids": contradicting,
            })
        return self.create_artifact(
            artifact_type="compendium", title=title, content=synthesis, source_ids=sources,
            domain=domain, collection=collection, scope=scope, source="source-linked synthesis",
            tags=[*(tags or []), "synthesis", "source-linked"], verification="unverified", confidence=0.5,
            custom_metadata={
                "synthesis_policy": "preserve conflicting source paths; do not auto-select a winner",
                "claim_map": normalized_claims,
                "source_count": len(sources),
            },
        )

    def recommend_types(self, context: str, *, limit: int = 7) -> dict[str, Any]:
        context = _safe_text(context, "context", maximum=8000)
        folded = context.casefold()
        ranked = []
        for kind, spec in ARTIFACT_SPECS.items():
            matched = [cue for cue in spec.cues if cue.casefold() in folded]
            # Phrase hits count more than a single loosely matched word; cues are curated per type.
            score = len(matched)
            if score:
                ranked.append((score, kind, matched))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        limit = max(1, min(int(limit), 20))
        if ranked:
            results = [
                {"artifact_type": kind, "label": ARTIFACT_SPECS[kind].label, "purpose": ARTIFACT_SPECS[kind].purpose,
                 "match_score": score, "matched_cues": cues}
                for score, kind, cues in ranked[:limit]
            ]
            method = "curated keyword-cue ranking"
        else:
            fallbacks = ["folio", "tome", "codex"]
            results = [
                {"artifact_type": kind, "label": ARTIFACT_SPECS[kind].label, "purpose": ARTIFACT_SPECS[kind].purpose,
                 "match_score": 0, "matched_cues": [], "fallback_reason": "No curated cue matched; general-purpose type."}
                for kind in fallbacks[:limit]
            ]
            method = "general-purpose fallback; no cue matched"
        return {"context": context, "recommendations": results, "method": method, "note": "Recommendations are deterministic routing hints, not an interpretation guarantee."}

    def build_concordance(self, *, limit_terms: int = 500) -> dict[str, Any]:
        limit_terms = max(1, min(int(limit_terms), 5000))
        records = self._load_artifact_records()
        postings: dict[str, set[str]] = {}
        titles: dict[str, str] = {}
        for record in records:
            config = record.metadata["codex_artifact"]
            titles[record.memory_id] = config.get("title", "Untitled")
            terms = set(tokenize(config.get("title", "")))
            for tag in record.tags:
                if tag == "codex" or tag.startswith(("artifact:", "domain:", "collection:")):
                    continue
                terms.update(tokenize(tag))
            terms.difference_update({"codex", "artifact", "domain", "collection", "title"})
            for term in terms:
                if len(term) < 3:
                    continue
                postings.setdefault(term, set()).add(record.memory_id)
        shared = [
            {"term": term, "artifact_ids": sorted(ids), "titles": [titles[item] for item in sorted(ids)], "document_frequency": len(ids)}
            for term, ids in postings.items() if len(ids) > 1
        ]
        shared.sort(key=lambda item: (-item["document_frequency"], item["term"]))
        return {
            "artifact_count": len(records), "shared_term_count": len(shared), "terms": shared[:limit_terms],
            "method": "title-and-tag inverted index; not semantic search",
            "records_scanned": len(records),
        }

    def audit_catalog(self) -> dict[str, Any]:
        records = self._load_artifact_records(include_invalid=True)
        by_id = {record.memory_id: record for record in records}
        problems: list[dict[str, Any]] = []
        parent_edges: dict[str, str] = {}
        with self.service.db.connect() as connection:
            links = [dict(row) for row in connection.execute(
                "SELECT memory_id, related_id, relation FROM memory_links ORDER BY memory_id, related_id, relation"
            ).fetchall()]
        link_keys = {(edge["memory_id"], edge["related_id"], edge["relation"]) for edge in links}
        for record in records:
            metadata = record.metadata if isinstance(record.metadata, dict) else {}
            config = metadata.get("codex_artifact")
            if not isinstance(config, dict):
                problems.append({"artifact_id": record.memory_id, "issue": "invalid_artifact_metadata"})
                continue
            if config.get("schema_version") != ARTIFACT_SCHEMA_VERSION:
                problems.append({"artifact_id": record.memory_id, "issue": "unsupported_artifact_schema", "schema_version": config.get("schema_version")})
                continue
            kind = config.get("artifact_type")
            if kind not in ARTIFACT_SPECS:
                problems.append({"artifact_id": record.memory_id, "issue": "unknown_artifact_type", "value": kind})
                continue
            if not str(config.get("title", "")).strip():
                problems.append({"artifact_id": record.memory_id, "issue": "missing_title"})
            if config.get("content_policy") != ARTIFACT_SPECS[kind].content_policy:
                problems.append({"artifact_id": record.memory_id, "issue": "content_policy_mismatch", "value": config.get("content_policy")})
            edition = config.get("edition")
            if isinstance(edition, bool) or not isinstance(edition, int) or edition < 1:
                problems.append({"artifact_id": record.memory_id, "issue": "invalid_edition", "value": edition})
            source_ids = config.get("source_ids", [])
            source_map = config.get("source_map", [])
            if not isinstance(source_ids, list) or any(not isinstance(s, str) for s in source_ids):
                problems.append({"artifact_id": record.memory_id, "issue": "invalid_source_ids"})
                source_ids = []
            if not isinstance(source_map, list):
                problems.append({"artifact_id": record.memory_id, "issue": "invalid_source_map"})
            elif {item.get("artifact_id") for item in source_map if isinstance(item, dict)} != set(source_ids):
                problems.append({"artifact_id": record.memory_id, "issue": "source_map_mismatch"})
            parent_id = config.get("parent_id")
            if parent_id:
                if not isinstance(parent_id, str):
                    problems.append({"artifact_id": record.memory_id, "issue": "invalid_parent_id"})
                elif parent_id == record.memory_id:
                    problems.append({"artifact_id": record.memory_id, "issue": "self_parent"})
                elif parent_id not in by_id:
                    problems.append({"artifact_id": record.memory_id, "issue": "missing_parent", "parent_id": parent_id})
                else:
                    parent_edges[record.memory_id] = parent_id
                    parent_metadata = by_id[parent_id].metadata if isinstance(by_id[parent_id].metadata, dict) else {}
                    parent_config = parent_metadata.get("codex_artifact", {})
                    parent_kind = parent_config.get("artifact_type") if isinstance(parent_config, dict) else None
                    if parent_kind in ARTIFACT_SPECS and not ARTIFACT_SPECS[parent_kind].can_contain_children:
                        problems.append({"artifact_id": record.memory_id, "issue": "parent_is_leaf", "parent_id": parent_id})
                    if (record.memory_id, parent_id, LinkRelation.RELATED_TO.value) not in link_keys:
                        problems.append({"artifact_id": record.memory_id, "issue": "missing_parent_link", "parent_id": parent_id})
            for source_id in source_ids:
                if source_id not in by_id:
                    problems.append({"artifact_id": record.memory_id, "issue": "missing_source", "source_id": source_id})
                elif (record.memory_id, source_id, LinkRelation.DERIVED_FROM.value) not in link_keys:
                    problems.append({"artifact_id": record.memory_id, "issue": "missing_source_link", "source_id": source_id})
            status = config.get("status")
            if status not in VALID_STATUSES:
                problems.append({"artifact_id": record.memory_id, "issue": "invalid_status", "status": status})
        cycles = self._parent_cycles(parent_edges)
        problems.extend({"artifact_id": artifact_id, "issue": "parent_cycle"} for artifact_id in cycles)
        core = self.service.audit_memory()
        return {
            "ok": bool(core.get("ok")) and not problems,
            "artifact_count": len(records),
            "artifact_types": sorted({r.metadata["codex_artifact"].get("artifact_type", "unknown") for r in records}),
            "catalog_problems": problems,
            "parent_cycles": cycles,
            "memory_integrity": core,
            "policy": "Audit reports lineage problems; it does not rewrite, delete, or choose among conflicting evidence.",
        }

    @staticmethod
    def _parent_cycles(edges: dict[str, str]) -> list[str]:
        cycles: set[str] = set()
        for start in edges:
            order: list[str] = []
            seen_at: dict[str, int] = {}
            node = start
            while node in edges:
                if node in seen_at:
                    cycles.update(order[seen_at[node]:])
                    break
                seen_at[node] = len(order)
                order.append(node)
                node = edges[node]
        return sorted(cycles)
