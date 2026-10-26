"""Persistent Möbius-style recall/review cycle.

The strip is an engineering metaphor: alternate traversal orientation and switch
between retrieval and revalidation lenses without resetting identity or history.
It does not claim to implement a geometric Möbius surface.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any

from .domain import MemoryRecord, parse_utc, utc_now
from .errors import ScanLimitExceeded, ValidationError
from .text import query_digest, tokenize

_REVIEW_STATES = {"inferred", "hypothesis", "unverified", "conflicted"}


def _review_reasons(record: MemoryRecord, conflicting_ids: set[str], now: datetime) -> list[str]:
    reasons: list[str] = []
    if record.verification in _REVIEW_STATES:
        reasons.append(f"verification_state:{record.verification}")
    if record.confidence < 0.4:
        reasons.append("low_confidence")
    review_at = parse_utc(record.review_at)
    if review_at is not None and review_at <= now:
        reasons.append("review_due")
    expires_at = parse_utc(record.expires_at)
    if expires_at is not None and expires_at <= now:
        reasons.append("expired")
    if record.memory_id in conflicting_ids:
        reasons.append("linked_contradiction")
    return reasons


def run_mobius_cycle(service: Any, *, query: str, limit: int = 8) -> dict[str, Any]:
    if not isinstance(query, str) or not query.strip():
        raise ValidationError("A non-empty query is required for a Möbius cycle.")
    terms = list(dict.fromkeys(tokenize(query)))
    if not terms or len(terms) > 64:
        raise ValidationError("The cycle query must contain 1–64 unique searchable terms.")
    limit = max(1, min(int(limit), 100))
    started = time.perf_counter()
    now = datetime.now(timezone.utc)
    query_hash = query_digest(query)

    # Hold one write transaction across read, evaluation, and checkpoint commit.
    # This makes cycle numbering/orientation atomic even if two processes request a cycle together.
    with service.db.transaction() as connection:
        state = connection.execute("SELECT * FROM mobius_state WHERE singleton_id = 1").fetchone()
        if state is None:
            raise RuntimeError("Möbius state is missing; initialize the database again.")
        start_orientation = state["orientation"]
        next_orientation = "reverse" if start_orientation == "forward" else "forward"
        order = "ASC" if start_orientation == "forward" else "DESC"
        cursor_before = state["cursor_id"]
        rows = connection.execute(
            f"SELECT * FROM memories ORDER BY created_at {order}, memory_id {order} LIMIT ?",
            (service.max_scan_records + 1,),
        ).fetchall()
        if len(rows) > service.max_scan_records:
            raise ScanLimitExceeded(
                f"Möbius cycle would scan more than {service.max_scan_records} records. Narrow the memory set before retrying."
            )
        records = [service.record_from_row(row) for row in rows]
        # Continue the cyclic traversal just after the last persisted cursor where possible.
        # A deleted cursor falls back to the current orientation's natural starting point.
        if cursor_before and records:
            cursor_index = next((i for i, record in enumerate(records) if record.memory_id == cursor_before), None)
            if cursor_index is not None:
                records = records[cursor_index + 1:] + records[:cursor_index + 1]
        hits = service.retriever.search(records, query, limit=limit, orientation=start_orientation)
        hit_ids = {hit.record.memory_id for hit in hits}

        # The reverse pass reviews relevant matches and explicit contradiction neighbors.
        # It never rewrites record content or promotes a hypothesis to a fact.
        link_rows = connection.execute(
            "SELECT memory_id, related_id FROM memory_links WHERE relation = 'contradicts'"
        ).fetchall()
        conflict_neighbors: dict[str, set[str]] = {}
        for row in link_rows:
            conflict_neighbors.setdefault(row["memory_id"], set()).add(row["related_id"])
        conflict_ids: set[str] = set()
        for hit_id in hit_ids:
            conflict_ids.add(hit_id)
            conflict_ids.update(conflict_neighbors.get(hit_id, set()))
        review_order = list(reversed(records))
        review_items: list[dict[str, Any]] = []
        for record in review_order:
            if record.memory_id not in conflict_ids:
                continue
            reasons = _review_reasons(record, set(conflict_neighbors), now)
            if record.memory_id not in hit_ids and "linked_contradiction" not in reasons:
                continue
            hit_score = next((hit.score for hit in hits if hit.record.memory_id == record.memory_id), 0.0)
            review_items.append({
                "memory_id": record.memory_id,
                "kind": record.kind,
                "verification": record.verification,
                "confidence": record.confidence,
                "score": round(hit_score, 6),
                "reasons": reasons or ["relevant_record_seen_from_reverse_orientation"],
                "content_preview": record.content[:240],
                "source": record.source,
            })
            if len(review_items) >= limit * 2:
                break

        cycle_number = int(state["cycle_count"]) + 1
        result_ids = [hit.record.memory_id for hit in hits]
        review_ids = [item["memory_id"] for item in review_items]
        cursor_after = review_order[-1].memory_id if review_order else None
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        connection.execute(
            "INSERT INTO mobius_cycles(cycle_number, starting_orientation, next_orientation, query_text, query_hash, "
            "result_ids_json, review_ids_json, cursor_before, cursor_after, records_scanned, elapsed_ms, created_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                cycle_number, start_orientation, next_orientation, query, query_hash,
                json.dumps(result_ids), json.dumps(review_ids), cursor_before, cursor_after,
                len(records), elapsed_ms, utc_now(),
            ),
        )
        connection.execute(
            "UPDATE mobius_state SET cycle_count = ?, orientation = ?, cursor_id = ?, last_query_hash = ?, "
            "last_result_ids_json = ?, last_review_ids_json = ?, updated_at = ? WHERE singleton_id = 1",
            (cycle_number, next_orientation, cursor_after, query_hash, json.dumps(result_ids), json.dumps(review_ids), utc_now()),
        )
        service.db.append_audit(connection, "mobius.cycle_completed", None, {
            "cycle_number": cycle_number,
            "starting_orientation": start_orientation,
            "next_orientation": next_orientation,
            "records_scanned": len(records),
            "result_count": len(result_ids),
            "review_count": len(review_ids),
        })

    return {
        "cycle_number": cycle_number,
        "starting_orientation": start_orientation,
        "next_orientation": next_orientation,
        "query": query,
        "records_scanned": len(records),
        "results": [hit.to_dict() for hit in hits],
        "review_candidates": review_items,
        "cursor_before": cursor_before,
        "cursor_after": cursor_after,
        "elapsed_ms": round(elapsed_ms, 3),
        "continuity": "Cycle number, orientation, cursor, last results, review IDs, and cycle history are persisted; the memory corpus is not reset.",
        "topology_note": "This is a software traversal/revalidation analogy inspired by a Möbius strip, not a geometric or cognitive equivalence claim.",
    }
