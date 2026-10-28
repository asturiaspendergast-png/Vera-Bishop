"""Command-line interface for Vera Codex."""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .domain import LinkRelation, MemoryKind, Sensitivity, VerificationState
from .errors import VeraCodexError, ValidationError
from .mana import ManaBudget, mana_status
from .ingestion import discover_text_files
from .service import MemoryService
from .spellbook import Spellbook
from .library import ARTIFACT_SPECS, VALID_STATUSES
from .evidence_graph import CLAIM_STATUSES

READ_GRANTS = {"memory.read"}
WRITE_GRANTS = {"memory.read", "memory.write"}
REVISE_GRANTS = {"memory.read", "memory.revise"}
LINK_GRANTS = {"memory.read", "memory.link"}
AUDIT_GRANTS = {"memory.audit", "memory.read"}
EXPORT_GRANTS = {"memory.export", "memory.read"}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vera-codex", description="Vera Codex — local-first spell-and-mana memory engine")
    parser.add_argument("--home", help="Local data directory (default: $VERA_CODEX_HOME or ~/.vera_codex)")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("init", help="Initialize the local database and show current state")
    commands.add_parser("spells", help="List registered spells, permissions, and preconditions")
    commands.add_parser("status", help="Show memory counts and Möbius continuity state")
    commands.add_parser("mana", help="Show operation budgets and recent mana ledger")
    commands.add_parser("conflicts", help="List explicit contradictory memory links")
    commands.add_parser("audit", help="Check content hashes, SQLite integrity, review dates, and expiry")

    ingest = commands.add_parser("ingest", help="Ingest allow-listed UTF-8 text files without executing them")
    ingest.add_argument("path")
    ingest.add_argument("--scope", default="default")
    ingest.add_argument("--kind", choices=[item.value for item in MemoryKind], default="source")
    ingest.add_argument("--sensitivity", choices=[item.value for item in Sensitivity], default="local")
    ingest.add_argument("--verification", choices=[item.value for item in VerificationState], default="unverified")
    ingest.add_argument("--tag", action="append", default=[])
    ingest.add_argument("--include-hidden", action="store_true")
    ingest.add_argument("--max-files", type=int, default=500)
    ingest.add_argument("--max-file-bytes", type=int, default=1_000_000)

    inscribe = commands.add_parser("inscribe", help="Store a memory without rewriting its text")
    inscribe.add_argument("--content", required=True, help="Exact text to store; use '-' to read from stdin")
    inscribe.add_argument("--kind", choices=[item.value for item in MemoryKind], default="semantic")
    inscribe.add_argument("--source", default="unspecified")
    inscribe.add_argument("--evidence-ref", action="append", default=[])
    inscribe.add_argument("--verification", choices=[item.value for item in VerificationState], default="unverified")
    inscribe.add_argument("--scope", default="default")
    inscribe.add_argument("--sensitivity", choices=[item.value for item in Sensitivity], default="local")
    inscribe.add_argument("--confidence", type=float, default=0.5)
    inscribe.add_argument("--tag", action="append", default=[])
    inscribe.add_argument("--relevant-at")
    inscribe.add_argument("--expires-at")
    inscribe.add_argument("--review-at")

    recall = commands.add_parser("recall", help="Search memory using offline concept-expanded lexical scoring")
    recall.add_argument("query")
    recall.add_argument("--limit", type=int, default=10)
    recall.add_argument("--kind", choices=[item.value for item in MemoryKind])
    recall.add_argument("--scope")

    cycle = commands.add_parser("cycle", help="Run a persistent Möbius recall/review cycle")
    cycle.add_argument("query")
    cycle.add_argument("--limit", type=int, default=8)

    inspect = commands.add_parser("inspect", help="Show one complete memory record")
    inspect.add_argument("memory_id")

    revise = commands.add_parser("revise", help="Revise a record and preserve its previous revision")
    revise.add_argument("memory_id")
    revise.add_argument("--reason", required=True)
    revise.add_argument("--content")
    revise.add_argument("--confidence", type=float)
    revise.add_argument("--verification", choices=[item.value for item in VerificationState])
    revise.add_argument("--source")
    revise.add_argument("--tag", action="append")
    revise.add_argument("--review-at")
    revise.add_argument("--expires-at")

    erase = commands.add_parser("erase", help="Permanently erase a record; explicit confirmation is mandatory")
    erase.add_argument("memory_id")
    erase.add_argument("--reason", required=True)
    erase.add_argument("--confirm", action="store_true", help="Confirm irreversible deletion")

    link = commands.add_parser("link", help="Link two records")
    link.add_argument("memory_id")
    link.add_argument("related_id")
    link.add_argument("--relation", choices=[item.value for item in LinkRelation], default="related_to")
    link.add_argument("--reason", default="")

    export = commands.add_parser("export", help="Export records and links as portable JSON")
    export.add_argument("destination")
    export.add_argument("--include-restricted", action="store_true", help="Explicitly include restricted records")

    backup = commands.add_parser("backup", help="Create a full local SQLite snapshot")
    backup.add_argument("destination")

    lore = commands.add_parser("lore", help="Manage the typed Magical Codex artifact library")
    lore_commands = lore.add_subparsers(dest="lore_command", required=True)
    lore_commands.add_parser("catalog", help="List artifact forms, purposes, context cues, and live counts")

    lore_list = lore_commands.add_parser("list", help="List/search artifacts in the library")
    lore_list.add_argument("--type", dest="artifact_type", choices=sorted(ARTIFACT_SPECS))
    lore_list.add_argument("--domain")
    lore_list.add_argument("--collection")
    lore_list.add_argument("--scope")
    lore_list.add_argument("--query")
    lore_list.add_argument("--limit", type=int, default=25)

    lore_create = lore_commands.add_parser("create", help="Create a typed artifact without executing its body")
    lore_create.add_argument("--type", dest="artifact_type", required=True, choices=sorted(ARTIFACT_SPECS))
    lore_create.add_argument("--title", required=True)
    lore_create.add_argument("--content", required=True, help="Body text; use '-' to read from standard input")
    lore_create.add_argument("--domain", default="general")
    lore_create.add_argument("--collection", default="default")
    lore_create.add_argument("--scope", default="default")
    lore_create.add_argument("--source", default="user-authored")
    lore_create.add_argument("--source-id", action="append", default=[])
    lore_create.add_argument("--parent-id")
    lore_create.add_argument("--tag", action="append", default=[])
    lore_create.add_argument("--verification", choices=[item.value for item in VerificationState], default="unverified")
    lore_create.add_argument("--sensitivity", choices=[item.value for item in Sensitivity])
    lore_create.add_argument("--confidence", type=float, default=0.5)
    lore_create.add_argument("--status", choices=sorted(VALID_STATUSES))
    lore_create.add_argument("--custom-metadata-json", help="JSON object for form-specific typed fields")

    lore_show = lore_commands.add_parser("show", help="Show an artifact and its cross-links")
    lore_show.add_argument("artifact_id")

    lore_link = lore_commands.add_parser("link", help="Link two typed artifacts")
    lore_link.add_argument("artifact_id")
    lore_link.add_argument("related_id")
    lore_link.add_argument("--relation", choices=[item.value for item in LinkRelation], default="related_to")
    lore_link.add_argument("--reason", default="")

    lore_compile = lore_commands.add_parser("compile", help="Create a source-linked compendium")
    lore_compile.add_argument("--title", required=True)
    lore_compile.add_argument("--synthesis", required=True, help="Synthesis text; use '-' to read from standard input")
    lore_compile.add_argument("--source-id", action="append", required=True, dest="source_ids")
    lore_compile.add_argument("--domain", default="research")
    lore_compile.add_argument("--collection", default="compendia")
    lore_compile.add_argument("--scope", default="default")
    lore_compile.add_argument("--tag", action="append", default=[])
    lore_compile.add_argument("--claim-map-json", help="Optional JSON array of claim/source dispositions")

    lore_revise = lore_commands.add_parser("revise", help="Revise an editable artifact body; immutable sources are protected")
    lore_revise.add_argument("artifact_id")
    lore_revise.add_argument("--reason", required=True)
    lore_revise.add_argument("--content", required=True, help="Replacement body; use '-' to read from standard input")

    lore_status = lore_commands.add_parser("set-status", help="Change an artifact's lifecycle status through allowed transitions")
    lore_status.add_argument("artifact_id")
    lore_status.add_argument("--status", required=True, choices=sorted(VALID_STATUSES))
    lore_status.add_argument("--reason", required=True)

    lore_recommend = lore_commands.add_parser("recommend", help="Recommend artifact forms from a purpose/context description")
    lore_recommend.add_argument("context")
    lore_recommend.add_argument("--limit", type=int, default=7)

    lore_commands.add_parser("audit", help="Audit artifact metadata, parent/source lineage, and underlying memory integrity")
    concordance = lore_commands.add_parser("concordance", help="Build a title/tag cross-reference report")
    concordance.add_argument("--limit-terms", type=int, default=500)

    explore = lore_commands.add_parser("explore", help="Export a self-contained offline HTML relationship explorer")
    explore.add_argument("destination", help="Output .html path")
    explore.add_argument("--include-private", action="store_true", help="Explicitly include private records")
    explore.add_argument("--include-restricted", action="store_true", help="Explicitly include restricted records")
    explore.add_argument("--include-content", action="store_true", help="Embed source content and link rationales (default: metadata only)")
    explore.add_argument("--overwrite", action="store_true", help="Replace an existing HTML export")

    evidence = commands.add_parser("evidence", help="Manage explicit claim/evidence relationships")
    evidence_commands = evidence.add_subparsers(dest="evidence_command", required=True)
    claim = evidence_commands.add_parser("claim", help="Create a claim node; begins as an explicitly labeled hypothesis")
    claim.add_argument("--statement", required=True)
    claim.add_argument("--source", default="user-authored claim")
    claim.add_argument("--scope", default="default")
    claim.add_argument("--confidence", type=float, default=0.5)
    claim.add_argument("--status", choices=sorted(CLAIM_STATUSES), default="unresolved")
    claim.add_argument("--sensitivity", choices=[item.value for item in Sensitivity], default="local")
    claim.add_argument("--tag", action="append", default=[])

    evidence_link = evidence_commands.add_parser("link", help="Link an existing record as supporting or contradicting evidence")
    evidence_link.add_argument("claim_id")
    evidence_link.add_argument("evidence_id")
    evidence_link.add_argument("--stance", choices=["supporting", "contradicting"], required=True)
    evidence_link.add_argument("--reason", default="")

    evidence_show = evidence_commands.add_parser("show", help="Show a claim and its linked evidence")
    evidence_show.add_argument("claim_id")
    evidence_list = evidence_commands.add_parser("list", help="List claim nodes")
    evidence_list.add_argument("--scope")
    evidence_list.add_argument("--limit", type=int, default=100)

    evidence_status = evidence_commands.add_parser("status", help="Set an explicit claim review status with a reason")
    evidence_status.add_argument("claim_id")
    evidence_status.add_argument("--status", required=True, choices=sorted(CLAIM_STATUSES))
    evidence_status.add_argument("--reason", required=True)

    evidence_report = evidence_commands.add_parser("report", help="Summarize claim statuses and evidence coverage")
    evidence_report.add_argument("--scope")
    evidence_report.add_argument("--limit", type=int, default=500)
    return parser


def _print(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, default=str))


def _payload_from_args(args: argparse.Namespace) -> dict[str, Any]:
    if args.command == "lore":
        sub = args.lore_command
        if sub == "catalog" or sub == "audit":
            return {}
        if sub == "list":
            return {key: getattr(args, key) for key in ("artifact_type", "domain", "collection", "scope", "query", "limit")}
        if sub == "create":
            content = sys.stdin.read() if args.content == "-" else args.content
            custom_metadata = None
            if args.custom_metadata_json:
                try:
                    custom_metadata = json.loads(args.custom_metadata_json)
                except json.JSONDecodeError as exc:
                    raise ValidationError(f"--custom-metadata-json must contain valid JSON: {exc.msg}") from exc
                if not isinstance(custom_metadata, dict):
                    raise ValidationError("--custom-metadata-json must decode to a JSON object.")
            return {
                "artifact_type": args.artifact_type, "title": args.title, "content": content,
                "domain": args.domain, "collection": args.collection, "scope": args.scope,
                "source": args.source, "source_ids": args.source_id, "parent_id": args.parent_id,
                "tags": args.tag, "verification": args.verification, "sensitivity": args.sensitivity,
                "confidence": args.confidence, "status": args.status, "custom_metadata": custom_metadata,
            }
        if sub == "show":
            return {"artifact_id": args.artifact_id}
        if sub == "link":
            return {"artifact_id": args.artifact_id, "related_id": args.related_id, "relation": args.relation, "reason": args.reason}
        if sub == "compile":
            synthesis = sys.stdin.read() if args.synthesis == "-" else args.synthesis
            claim_map = None
            if args.claim_map_json:
                try:
                    claim_map = json.loads(args.claim_map_json)
                except json.JSONDecodeError as exc:
                    raise ValidationError(f"--claim-map-json must contain valid JSON: {exc.msg}") from exc
                if not isinstance(claim_map, list):
                    raise ValidationError("--claim-map-json must decode to a JSON array.")
            return {"title": args.title, "synthesis": synthesis, "source_ids": args.source_ids,
                    "domain": args.domain, "collection": args.collection, "scope": args.scope, "tags": args.tag,
                    "claim_map": claim_map}
        if sub == "revise":
            content = sys.stdin.read() if args.content == "-" else args.content
            return {"artifact_id": args.artifact_id, "reason": args.reason, "content": content}
        if sub == "set-status":
            return {"artifact_id": args.artifact_id, "status": args.status, "reason": args.reason}
        if sub == "recommend":
            return {"context": args.context, "limit": args.limit}
        if sub == "concordance":
            return {"limit_terms": args.limit_terms}
        if sub == "explore":
            return {"destination": args.destination, "include_private": args.include_private,
                    "include_restricted": args.include_restricted, "include_content": args.include_content,
                    "overwrite": args.overwrite}
    if args.command == "evidence":
        sub = args.evidence_command
        if sub == "claim":
            return {"statement": args.statement, "source": args.source, "scope": args.scope,
                    "confidence": args.confidence, "status": args.status, "sensitivity": args.sensitivity,
                    "tags": args.tag}
        if sub == "link":
            return {"claim_id": args.claim_id, "evidence_id": args.evidence_id,
                    "stance": args.stance, "reason": args.reason}
        if sub == "show":
            return {"claim_id": args.claim_id}
        if sub == "list":
            return {"scope": args.scope, "limit": args.limit}
        if sub == "status":
            return {"claim_id": args.claim_id, "status": args.status, "reason": args.reason}
        if sub == "report":
            return {"scope": args.scope, "limit": args.limit}
    if args.command == "inscribe":
        content = sys.stdin.read() if args.content == "-" else args.content
        return {
            "content": content,
            "kind": args.kind,
            "source": args.source,
            "evidence_refs": args.evidence_ref,
            "verification": args.verification,
            "scope": args.scope,
            "sensitivity": args.sensitivity,
            "confidence": args.confidence,
            "tags": args.tag,
            "relevant_at": args.relevant_at,
            "expires_at": args.expires_at,
            "review_at": args.review_at,
        }
    if args.command == "recall":
        return {"query": args.query, "limit": args.limit, "kind": args.kind, "scope": args.scope}
    if args.command == "cycle":
        return {"query": args.query, "limit": args.limit}
    if args.command == "inspect":
        return {"memory_id": args.memory_id}
    if args.command == "revise":
        payload = {"memory_id": args.memory_id, "reason": args.reason}
        for key in ("content", "confidence", "verification", "source", "review_at", "expires_at"):
            value = getattr(args, key)
            if value is not None:
                payload[key] = value
        if args.tag is not None:
            payload["tags"] = args.tag
        return payload
    if args.command == "erase":
        return {"memory_id": args.memory_id, "reason": args.reason}
    if args.command == "link":
        return {"memory_id": args.memory_id, "related_id": args.related_id, "relation": args.relation, "reason": args.reason}
    if args.command == "export":
        return {"destination": args.destination, "include_restricted": args.include_restricted}
    if args.command == "backup":
        return {"destination": args.destination}
    return {}


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        service = MemoryService(args.home)
        if args.command == "lore":
            book = Spellbook(service)
            sub = args.lore_command
            payload = _payload_from_args(args)
            mapping = {
                "catalog": ("spell_describe_codex_catalog", {"codex.read"}),
                "list": ("spell_index_codex_library", {"codex.read"}),
                "create": ("spell_create_codex_artifact", {"codex.write"}),
                "show": ("spell_retrieve_codex_artifact", {"codex.read"}),
                "link": ("spell_link_codex_artifacts", {"codex.link"}),
                "compile": ("spell_compile_compendium", {"codex.compile"}),
                "revise": ("spell_revise_codex_artifact", {"codex.write"}),
                "set-status": ("spell_set_codex_artifact_status", {"codex.admin"}),
                "recommend": ("spell_recommend_codex_artifact_types", {"codex.read"}),
                "audit": ("spell_validate_codex_library", {"codex.audit"}),
                "concordance": ("spell_build_concordance", {"codex.read"}),
                "explore": ("spell_export_codex_explorer", {"codex.export"}),
            }
            spell, grants = mapping[sub]
            _print(book.invoke(spell, payload, grants=grants))
            return 0
        if args.command == "evidence":
            book = Spellbook(service)
            sub = args.evidence_command
            payload = _payload_from_args(args)
            mapping = {
                "claim": ("spell_create_evidence_claim", WRITE_GRANTS),
                "link": ("spell_link_claim_evidence", LINK_GRANTS),
                "show": ("spell_show_evidence_claim", READ_GRANTS),
                "list": ("spell_list_evidence_claims", READ_GRANTS),
                "status": ("spell_set_evidence_claim_status", REVISE_GRANTS),
                "report": ("spell_report_evidence_graph", AUDIT_GRANTS),
            }
            spell, grants = mapping[sub]
            _print(book.invoke(spell, payload, grants=grants))
            return 0
        if args.command == "init":
            _print({"initialized": True, **service.status()})
            return 0
        if args.command == "spells":
            book = Spellbook(service)
            _print({"spell_count": len(book.list_spells()), "spells": book.list_spells()})
            return 0
        if args.command == "status":
            _print(service.status())
            return 0
        if args.command == "mana":
            _print(mana_status(service.db, ManaBudget()))
            return 0
        if args.command in {"conflicts", "audit"}:
            book = Spellbook(service)
            spell = "spell_reconcile_contradictions" if args.command == "conflicts" else "spell_audit_memory"
            grants = READ_GRANTS | AUDIT_GRANTS
            _print(book.invoke(spell, {}, grants=grants))
            return 0

        if args.command == "ingest":
            discovery = discover_text_files(
                args.path,
                include_hidden=args.include_hidden,
                max_files=args.max_files,
                max_file_bytes=args.max_file_bytes,
            )
            book = Spellbook(service)
            items: list[dict[str, Any]] = []
            created = unchanged = failed = 0
            for candidate in discovery["candidates"]:
                payload = {
                    "path": str(candidate.path),
                    "source_label": candidate.source_label,
                    "relative_path": candidate.relative_path,
                    "scope": args.scope,
                    "kind": args.kind,
                    "sensitivity": args.sensitivity,
                    "verification": args.verification,
                    "tags": args.tag,
                }
                try:
                    result = book.invoke("spell_ingest_text_file", payload, grants={"memory.ingest"})
                    item_record = result["record"]
                    if result["created"]:
                        created += 1
                    else:
                        unchanged += 1
                    items.append({
                        "source": result["source"],
                        "memory_id": item_record["memory_id"],
                        "created": result["created"],
                        "unchanged": result["unchanged"],
                        "supersedes_ids": result.get("supersedes_ids", []),
                    })
                except (VeraCodexError, OSError) as exc:
                    failed += 1
                    items.append({"source": candidate.source_label, "error": str(exc), "error_type": type(exc).__name__})
            _print({
                "root_label": discovery["root_label"],
                "files_discovered": discovery["candidate_count"],
                "created": created,
                "unchanged": unchanged,
                "failed": failed,
                "skipped_by_reason": discovery["skipped"],
                "items": items,
                "note": "Only UTF-8 text files on the allow-list are read. File content is stored as data and never executed.",
            })
            return 1 if failed else 0

        book = Spellbook(service)
        payload = _payload_from_args(args)
        if args.command == "inscribe":
            grants = WRITE_GRANTS
            spell = "spell_inscribe_memory"
        elif args.command == "recall":
            grants, spell = READ_GRANTS, "spell_recall_memory"
        elif args.command == "cycle":
            grants, spell = READ_GRANTS, "spell_run_mobius_cycle"
        elif args.command == "inspect":
            grants, spell = READ_GRANTS, "spell_inspect_memory"
        elif args.command == "revise":
            grants, spell = REVISE_GRANTS, "spell_revise_memory"
        elif args.command == "erase":
            if not args.confirm:
                parser.error("erase is irreversible; add --confirm to authorize deletion")
            grants, spell = READ_GRANTS | {"memory.erase"}, "spell_erase_memory"
        elif args.command == "link":
            grants, spell = LINK_GRANTS, "spell_link_memories"
        elif args.command == "export":
            grants, spell = EXPORT_GRANTS, "spell_export_memory"
        elif args.command == "backup":
            grants, spell = EXPORT_GRANTS, "spell_backup_memory"
        else:
            parser.error(f"Unsupported command: {args.command}")
            return 2
        _print(book.invoke(spell, payload, grants=grants))
        return 0
    except VeraCodexError as exc:
        print(f"vera-codex: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("vera-codex: interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
