"""Tools — measure the Codex Möbius 0.3.0 upgrade against the 0.1.0 baseline.

What this measures, and nothing more:

* **Retrieval A/B.** Two engines, the same records, the same query. The baseline
  lexical ranker is still in the package, so the comparison is real: a record
  that shares no word with the query is found by the concept-expanded engine and
  missed by the lexical one. The probe prints the aliases that did the work.
* **Wiring.** The A/B also runs through ``CodexBridge`` — Vera's own recall port —
  so this is not a demonstration of a class only the probe uses.
* **Evidence graph.** A claim with one supporting and one contradicting link
  stays ``unresolved`` until a human gives a reason; both links remain visible.
* **Artifact library.** A papyrus body is refused in-place revision while its
  lifecycle status still moves.
* **The kept correction.** The chunked, byte-capped reader from this project is
  still present after the upgrade, with a discovery cap larger than one record.

What it is not: embeddings, a semantic model, or truth inference. Concept
groups are curated in the package source and visible in the output.

Usage:
    python -m vera_bishop.tools.codex_probe
    python -m vera_bishop.tools.codex_probe --json
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

import vera_bishop.vendor.veracodex as veracodex
from vera_bishop.branches.memory.codex_bridge import CodexBridge
from vera_bishop.vendor.veracodex import CodexLibrary, EvidenceGraph, LexicalRetriever, MemoryService
from vera_bishop.vendor.veracodex.errors import ValidationError
from vera_bishop.vendor.veracodex.ingestion import MAX_DISCOVERY_BYTES
from vera_bishop.vendor.veracodex.service import MAX_CONTENT_BYTES

ALIAS_ONLY = "The archive keeps every record; persistence survives a restart."
DISTRACTOR = "The kettle sits on the bench."
CLAIM = "The observatory orbit is stable."
SUPPORT = "Three observations agree the observatory orbit is stable."
AGAINST = "One observation shows the observatory orbit drifting."


def _recall(service: MemoryService, query: str) -> dict[str, Any]:
    result = service.recall_memory(query=query, limit=5, scope="probe")
    return {
        "match_count": result["match_count"],
        "contents": [hit["content"] for hit in result["results"]],
        "expanded_terms": [
            term
            for hit in result["results"]
            for term in hit.get("retrieval", {}).get("expanded_terms", [])
        ],
        "matched_terms": [
            term
            for hit in result["results"]
            for term in hit.get("retrieval", {}).get("matched_terms", [])
        ],
        "retrieval_mode": result["retrieval_mode"],
    }


def run() -> dict[str, Any]:
    home = Path(tempfile.mkdtemp(prefix="vera-codex-probe-"))
    try:
        service = MemoryService(home)
        for content in (ALIAS_ONLY, DISTRACTOR):
            service.inscribe_memory(
                content=content,
                kind="semantic",
                source="codex-probe",
                scope="probe",
                sensitivity="local",
                verification="direct_observation",
                confidence=0.6,
            )

        # A/B on the same records: expanded (default) against lexical (baseline).
        expanded = _recall(service, "recall")
        baseline_service = MemoryService(home)
        baseline_service.retriever = LexicalRetriever()
        baseline = _recall(baseline_service, "recall")

        # The same question through Vera's own port, not the service directly.
        # The bridge is scoped (that is the point of it), so it is opened on the
        # probe's scope rather than the default one.
        bridge = CodexBridge(home, scope="probe")
        bridged = [
            hit["content"]
            for hit in bridge.recall("recall", limit=5)
        ]

        # Evidence graph: links do not decide truth; a person does, with a reason.
        graph = EvidenceGraph(service)
        claim_id = graph.create_claim(statement=CLAIM, scope="probe")["claim"]["claim_id"]
        support_id = service.inscribe_memory(
            content=SUPPORT, kind="episodic", source="codex-probe", scope="probe",
            sensitivity="local", verification="direct_observation", confidence=0.7,
        )["record"]["memory_id"]
        against_id = service.inscribe_memory(
            content=AGAINST, kind="episodic", source="codex-probe", scope="probe",
            sensitivity="local", verification="direct_observation", confidence=0.4,
        )["record"]["memory_id"]
        graph.link_evidence(claim_id=claim_id, evidence_id=support_id, stance="supporting", reason="three agree")
        graph.link_evidence(claim_id=claim_id, evidence_id=against_id, stance="contradicting", reason="one drifts")
        before = graph.get_claim(claim_id)
        after = graph.set_status(claim_id=claim_id, status="contested", reason="two sources disagree")
        missing_reason = None
        try:
            graph.set_status(claim_id=claim_id, status="supported", reason="")
        except ValidationError as exc:
            missing_reason = str(exc)

        # Artifact library: papyrus is body-protected, lifecycle is not.
        library = CodexLibrary(service)
        artifact_id = library.create_artifact(
            artifact_type="papyrus", title="Source capture",
            content="Original wording.", scope="probe",
        )["artifact"]["artifact_id"]
        body_edit = None
        try:
            service.revise_memory(memory_id=artifact_id, reason="edit", content="Changed wording.")
        except ValidationError as exc:
            body_edit = str(exc)
        archived = library.set_status(artifact_id=artifact_id, status="archived", reason="superseded")

        return {
            "version": veracodex.__version__,
            "exported": len(veracodex.__all__),
            "artifact_types": len(veracodex.artifact_types()),
            "retrieval": {
                "query": "recall",
                "expanded": expanded,
                "baseline": baseline,
                "through_bridge": bridged,
            },
            "evidence_graph": {
                "claim": CLAIM,
                "status_before": before["status"],
                "support_count": before["support_count"],
                "contradiction_count": before["contradiction_count"],
                "balance_label": before["evidence_balance_label"],
                "stances": sorted({item["stance"] for item in before["evidence"]}),
                "status_after": after["claim"]["status"],
                "previous_status": after["previous_status"],
                "revision": after["claim"]["revision"],
                "blank_reason_refused": missing_reason,
            },
            "artifacts": {
                "artifact_id": artifact_id,
                "body_edit_refused": body_edit,
                "status_before": archived.get("previous_status"),
                "status_after": archived.get("status"),
            },
            "ingestion": {
                "max_discovery_bytes": MAX_DISCOVERY_BYTES,
                "max_record_bytes": MAX_CONTENT_BYTES,
                "chunked_reader_kept": MAX_DISCOVERY_BYTES > MAX_CONTENT_BYTES,
            },
            "note": ("concept groups are curated in veracodex/retrieval.py; this is "
                     "lexical expansion, not an embedding model, and it decides nothing "
                     "about truth"),
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def summarise(report: dict[str, Any]) -> None:
    retrieval = report["retrieval"]
    print(f"engine                veracodex {report['version']} "
          f"({report['exported']} exports, {report['artifact_types']} artifact types)")
    print(f"query                 {retrieval['query']!r}")
    print(f"  baseline lexical    {retrieval['baseline']['match_count']} hits "
          f"{retrieval['baseline']['contents']}")
    print(f"  concept-expanded    {retrieval['expanded']['match_count']} hits "
          f"{retrieval['expanded']['contents']}")
    print(f"  matched original    {retrieval['expanded']['matched_terms'] or '[] (no shared word)'}")
    print(f"  matched aliases     {retrieval['expanded']['expanded_terms']}")
    print(f"  through CodexBridge {len(retrieval['through_bridge'])} hits "
          f"{retrieval['through_bridge']}")

    graph = report["evidence_graph"]
    print(f"claim                 {graph['claim']!r}")
    print(f"  evidence linked     support={graph['support_count']} "
          f"contradiction={graph['contradiction_count']} -> {graph['balance_label']}")
    print(f"  status              {graph['status_before']} (links changed it: no)")
    print(f"  explicit change     {graph['previous_status']} -> {graph['status_after']} "
          f"at revision {graph['revision']}")
    print(f"  blank reason        {'refused' if graph['blank_reason_refused'] else 'ACCEPTED (bad)'}")

    artifacts = report["artifacts"]
    print(f"artifact body edit    {'refused' if artifacts['body_edit_refused'] else 'ALLOWED (bad)'}")
    print(f"  lifecycle           {artifacts['status_before']} -> {artifacts['status_after']}")

    ingestion = report["ingestion"]
    print(f"kept reader           discovery cap {ingestion['max_discovery_bytes']:,} B "
          f"> record cap {ingestion['max_record_bytes']:,} B "
          f"-> {ingestion['chunked_reader_kept']}")
    print(f"note                  {report['note']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure the Codex Möbius 0.3.0 upgrade.")
    parser.add_argument("--json", action="store_true", help="print the raw report")
    args = parser.parse_args(argv)

    report = run()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    else:
        summarise(report)
    failures = [
        report["retrieval"]["baseline"]["match_count"] != 0,
        report["retrieval"]["expanded"]["match_count"] < 1,
        len(report["retrieval"]["through_bridge"]) < 1,
        report["evidence_graph"]["status_before"] != "unresolved",
        not report["evidence_graph"]["blank_reason_refused"],
        not report["artifacts"]["body_edit_refused"],
        not report["ingestion"]["chunked_reader_kept"],
    ]
    return 1 if any(failures) else 0


if __name__ == "__main__":
    raise SystemExit(main())
