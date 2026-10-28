"""Source-linked claim/evidence graph built on the existing memory ledger.

Claims are ordinary, auditable memory records with a small typed metadata contract.
Edges reuse the existing memory_links relation table, avoiding schema migration and
keeping source artifacts, claims, and evidence in one provenance graph.
"""
from __future__ import annotations

import json
from collections import Counter
from typing import Any

from .domain import utc_now
from .errors import MemoryNotFound, ValidationError
from .text import content_digest

CLAIM_SCHEMA_VERSION = 1
CLAIM_STATUSES = {"unresolved", "under_review", "supported", "contested", "rejected", "superseded"}
STANCE_TO_RELATION = {"supporting": "supports", "contradicting": "contradicts"}


class EvidenceGraph:
    """Manage explicit claims and evidence links without auto-deciding truth."""

    def __init__(self, service: Any):
        self.service = service

    def create_claim(
        self,
        *,
        statement: str,
        source: str = "user-authored claim",
        scope: str = "default",
        confidence: float = 0.5,
        status: str = "unresolved",
        tags: list[str] | None = None,
        sensitivity: str = "local",
    ) -> dict[str, Any]:
        statement = str(statement).strip()
        if not statement:
            raise ValidationError("Claim statement must not be empty.")
        if len(statement.encode("utf-8")) > 1_000_000:
            raise ValidationError("Claim statement exceeds 1,000,000 UTF-8 bytes.")
        if status not in CLAIM_STATUSES:
            raise ValidationError(f"Invalid claim status {status!r}; allowed: {', '.join(sorted(CLAIM_STATUSES))}.")
        claim_meta = {
            "evidence_graph": {
                "schema_version": CLAIM_SCHEMA_VERSION,
                "node_type": "claim",
                "claim_key": content_digest(statement.casefold().strip()),
                "status": status,
                "created_by": "evidence-graph",
                "truth_policy": "No automatic status changes; evidence links are inspectable and may conflict.",
            }
        }
        result = self.service.inscribe_memory(
            content=statement,
            kind="semantic",
            source=source,
            verification="hypothesis",
            scope=scope,
            sensitivity=sensitivity,
            confidence=confidence,
            tags=["claim", "evidence-graph", *(tags or [])],
            metadata=claim_meta,
        )
        return {"created": True, "claim": self.get_claim(result["record"]["memory_id"])}

    @staticmethod
    def _is_claim(record: dict[str, Any]) -> bool:
        meta = record.get("metadata") or {}
        graph = meta.get("evidence_graph") if isinstance(meta, dict) else None
        return isinstance(graph, dict) and graph.get("schema_version") == CLAIM_SCHEMA_VERSION and graph.get("node_type") == "claim"

    def _require_claim(self, claim_id: str) -> dict[str, Any]:
        record = self.service.inspect_memory(claim_id)
        if not self._is_claim(record):
            raise ValidationError(f"Record {claim_id!r} is not a registered evidence-graph claim.")
        return record

    def link_evidence(
        self,
        *,
        claim_id: str,
        evidence_id: str,
        stance: str,
        reason: str = "",
    ) -> dict[str, Any]:
        claim = self._require_claim(claim_id)
        evidence = self.service.inspect_memory(evidence_id)
        if claim_id == evidence_id:
            raise ValidationError("A claim cannot be its own evidence.")
        if stance not in STANCE_TO_RELATION:
            raise ValidationError(f"stance must be one of: {', '.join(sorted(STANCE_TO_RELATION))}.")
        reason = str(reason).strip()
        if len(reason) > 2048:
            raise ValidationError("Evidence rationale must be at most 2048 characters.")
        relation = STANCE_TO_RELATION[stance]
        link = self.service.link_memories(
            memory_id=evidence_id,
            related_id=claim_id,
            relation=relation,
            reason=reason,
        )
        return {
            "linked": True,
            "claim_id": claim_id,
            "evidence_id": evidence_id,
            "stance": stance,
            "relation": relation,
            "evidence_verification": evidence.get("verification"),
            "claim_status_unchanged": (claim.get("metadata", {}).get("evidence_graph", {}) or {}).get("status", "unresolved"),
            "link": link,
        }

    def list_claims(self, *, scope: str | None = None, limit: int = 100) -> dict[str, Any]:
        limit = max(1, min(int(limit), 500))
        clauses = ["metadata_json LIKE '%\"evidence_graph\"%'", "metadata_json LIKE '%\"node_type\": \"claim\"%'"]
        params: list[Any] = []
        if scope:
            clauses.append("scope = ?")
            params.append(scope)
        with self.service.db.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM memories WHERE " + " AND ".join(clauses) + " ORDER BY created_at DESC, memory_id DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
        claims = []
        for row in rows:
            record = self.service.record_from_row(row).to_dict()
            if self._is_claim(record):
                claim = record["metadata"]["evidence_graph"]
                claims.append({
                    "claim_id": record["memory_id"],
                    "statement": record["content"],
                    "status": claim.get("status", "unresolved"),
                    "scope": record["scope"],
                    "verification": record["verification"],
                    "confidence": record["confidence"],
                    "created_at": record["created_at"],
                    "revision": record["revision"],
                })
        return {"claim_count": len(claims), "claims": claims, "status_is_explicit": True}

    def get_claim(self, claim_id: str) -> dict[str, Any]:
        claim = self._require_claim(claim_id)
        with self.service.db.connect() as connection:
            rows = connection.execute(
                "SELECT l.memory_id, l.related_id, l.relation, l.reason, l.created_at, "
                "a.kind AS a_kind, a.content AS a_content, a.source AS a_source, a.verification AS a_verification, a.confidence AS a_confidence, a.sensitivity AS a_sensitivity, a.metadata_json AS a_metadata, "
                "b.kind AS b_kind, b.content AS b_content, b.source AS b_source, b.verification AS b_verification, b.confidence AS b_confidence, b.sensitivity AS b_sensitivity, b.metadata_json AS b_metadata "
                "FROM memory_links l JOIN memories a ON a.memory_id=l.memory_id "
                "JOIN memories b ON b.memory_id=l.related_id "
                "WHERE (l.memory_id=? OR l.related_id=?) AND l.relation IN ('supports','contradicts') "
                "ORDER BY l.created_at, l.memory_id, l.related_id",
                (claim_id, claim_id),
            ).fetchall()
        evidence_by_key: dict[tuple[str, str], dict[str, Any]] = {}
        for row in rows:
            relation = row["relation"]
            if relation == "supports":
                # Supporting edges are directional: evidence -> claim.
                if row["related_id"] != claim_id:
                    continue
                evidence_id = row["memory_id"]
                content = row["a_content"]
                kind = row["a_kind"]
                source = row["a_source"]
                verification = row["a_verification"]
                confidence = row["a_confidence"]
                sensitivity = row["a_sensitivity"]
            else:
                evidence_id = row["related_id"] if row["memory_id"] == claim_id else row["memory_id"]
                if evidence_id == claim_id:
                    continue
                is_a = row["memory_id"] == evidence_id
                content = row["a_content"] if is_a else row["b_content"]
                kind = row["a_kind"] if is_a else row["b_kind"]
                source = row["a_source"] if is_a else row["b_source"]
                verification = row["a_verification"] if is_a else row["b_verification"]
                confidence = row["a_confidence"] if is_a else row["b_confidence"]
                sensitivity = row["a_sensitivity"] if is_a else row["b_sensitivity"]
            key = (evidence_id, relation)
            evidence_by_key[key] = {
                "evidence_id": evidence_id,
                "stance": "supporting" if relation == "supports" else "contradicting",
                "relation": relation,
                "kind": kind,
                "source": source,
                "verification": verification,
                "confidence": float(confidence),
                "sensitivity": sensitivity,
                "content": content,
                "reason": row["reason"],
                "linked_at": row["created_at"],
            }
        graph_data = claim.get("metadata", {}).get("evidence_graph", {})
        evidence = sorted(evidence_by_key.values(), key=lambda item: (item["stance"], item["evidence_id"]))
        support_count = sum(item["stance"] == "supporting" for item in evidence)
        contradict_count = sum(item["stance"] == "contradicting" for item in evidence)
        derived_assessment = "mixed evidence" if support_count and contradict_count else "support linked" if support_count else "contradiction linked" if contradict_count else "no linked evidence"
        return {
            "claim_id": claim_id,
            "statement": claim["content"],
            "status": graph_data.get("status", "unresolved"),
            "status_policy": "An explicit status is not automatically changed when edges are added.",
            "claim_key": graph_data.get("claim_key"),
            "scope": claim["scope"],
            "source": claim["source"],
            "confidence": claim["confidence"],
            "verification": claim["verification"],
            "revision": claim["revision"],
            "created_at": claim["created_at"],
            "evidence_count": len(evidence),
            "support_count": support_count,
            "contradiction_count": contradict_count,
            "evidence_balance_label": derived_assessment,
            "evidence": evidence,
        }

    def set_status(self, *, claim_id: str, status: str, reason: str) -> dict[str, Any]:
        if status not in CLAIM_STATUSES:
            raise ValidationError(f"Invalid claim status {status!r}; allowed: {', '.join(sorted(CLAIM_STATUSES))}.")
        reason = str(reason).strip()
        if not reason:
            raise ValidationError("A reason is required for a claim-status change.")
        if len(reason) > 2048:
            raise ValidationError("Status-change reason must be at most 2048 characters.")
        with self.service.db.transaction() as connection:
            row = connection.execute("SELECT * FROM memories WHERE memory_id=?", (claim_id,)).fetchone()
            if row is None:
                raise MemoryNotFound(f"Memory not found: {claim_id}")
            old = self.service.record_from_row(row)
            if not self._is_claim(old.to_dict()):
                raise ValidationError(f"Record {claim_id!r} is not a registered evidence-graph claim.")
            metadata = dict(old.metadata)
            graph = dict(metadata["evidence_graph"])
            previous_status = graph.get("status", "unresolved")
            graph["status"] = status
            graph["last_status_reason"] = reason
            graph["status_changed_at"] = utc_now()
            metadata["evidence_graph"] = graph
            metadata_json = json.dumps(metadata, ensure_ascii=False, sort_keys=True, allow_nan=False)
            snapshot = json.dumps(old.to_dict(), ensure_ascii=False, sort_keys=True)
            connection.execute(
                "INSERT INTO memory_revisions(memory_id, revision_number, snapshot_json, reason, created_at) VALUES(?, ?, ?, ?, ?)",
                (claim_id, old.revision, snapshot, reason, utc_now()),
            )
            connection.execute(
                "UPDATE memories SET metadata_json=?, updated_at=?, revision=? WHERE memory_id=?",
                (metadata_json, utc_now(), old.revision + 1, claim_id),
            )
            self.service.db.append_audit(connection, "evidence.claim_status_changed", claim_id, {
                "from": previous_status, "to": status, "reason": reason,
            })
        return {"updated": True, "previous_status": previous_status, "claim": self.get_claim(claim_id)}

    def report(self, *, scope: str | None = None, limit: int = 500) -> dict[str, Any]:
        listing = self.list_claims(scope=scope, limit=limit)
        counts = Counter(claim["status"] for claim in listing["claims"])
        details = [self.get_claim(claim["claim_id"]) for claim in listing["claims"]]
        return {
            "claim_count": len(details),
            "status_counts": dict(sorted(counts.items())),
            "claims_with_no_evidence": sum(not item["evidence_count"] for item in details),
            "claims_with_mixed_evidence": sum(bool(item["support_count"] and item["contradiction_count"]) for item in details),
            "evidence_edge_count": sum(item["evidence_count"] for item in details),
            "claims": details,
            "truth_policy": "Graph links describe recorded support or contradiction; they do not prove a claim true or false.",
        }
