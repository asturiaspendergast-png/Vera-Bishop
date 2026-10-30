"""Memory — teaching Vera a folder of text.

The codex can already store one allow-listed text file safely. Until now only
its own command line exposed that, so Vera's port had no way to learn from a
directory. This module is the port: discover, bound, write, and report.

Three rules are deliberate.

* **Text, never code.** Only the vendor allow-list is read, the body is decoded
  strictly as UTF-8, NUL bytes are refused, and the content is stored as data.
  Nothing found in a folder is imported or executed.
* **Two caps, not one.** ``max_file_bytes`` stops a single huge file;
  ``max_total_bytes`` stops five hundred merely-large ones. A file that does
  not fit the budget is counted under ``total_budget`` rather than skipped
  silently.
* **No clock and no threads.** Files are visited in sorted order and the report
  is the same for the same tree. Ingestion is a host action, not a tick action;
  the loop never calls this on its own.

A file over ``max_file_bytes`` is skipped unless ``chunk_over_cap`` is set. In
that mode it is streamed into parts smaller than one codex record, each part
carries its exact character offsets and the parent file's SHA-256, and the
parts are independently idempotent. A generated 3 MB artefact can therefore be
read without pretending the codex's 1 MB record cap does not exist.

Re-ingesting the same tree is idempotent: the vendor reader hashes the body and
returns ``unchanged`` instead of writing a second record. A changed file
supersedes the old record, keeping the original. A changed chunked file
supersedes every prior part of that file, even when the part count changed and
no old part label survives.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Iterable

from ...vendor.veracodex.errors import ValidationError, VeraCodexError
from ...vendor.veracodex.ingestion import (
    MAX_DISCOVERY_BYTES,
    _is_allowed_text_file,
    _is_sensitive_name,
    discover_text_files,
    ingest_text_file,
)
from ...vendor.veracodex.service import MAX_CONTENT_BYTES, MemoryService
from ...vendor.veracodex.text import content_digest

#: A lesson corpus is hundreds of small files; a model folder is a handful of
#: enormous ones. These defaults keep one command from becoming a bulk import.
DEFAULT_MAX_FILES = 200
DEFAULT_MAX_FILE_BYTES = 256_000
DEFAULT_MAX_TOTAL_BYTES = 8_000_000

#: 120k characters is at most 480k UTF-8 bytes, comfortably below the codex's
#: 1 MB record cap even for four-byte code points.
DEFAULT_CHUNK_CHARS = 120_000
MAX_CHUNK_CHARS = 200_000
MAX_CHUNKED_FILE_BYTES = MAX_DISCOVERY_BYTES
DEFAULT_MAX_PARTS = 1000


def _note(counts: dict[str, int], reason: str) -> None:
    counts[reason] = counts.get(reason, 0) + 1


def _check_chunking(chunk_chars: int, max_parts: int, max_chunked_bytes: int) -> None:
    if not 1 <= chunk_chars <= MAX_CHUNK_CHARS:
        raise ValueError(f"chunk_chars must be between 1 and {MAX_CHUNK_CHARS}")
    if max_parts < 1:
        raise ValueError("max_parts must be at least 1")
    if not 1 <= max_chunked_bytes <= MAX_CHUNKED_FILE_BYTES:
        raise ValueError(f"max_chunked_bytes must be between 1 and {MAX_CHUNKED_FILE_BYTES}")


def _supersede(service: MemoryService, memory_id: str, previous: Iterable[dict[str, Any]]) -> int:
    """Link one current part to every older part it replaces. Returns the count."""
    linked = 0
    for old in list(previous)[:50]:
        old_id = str(old.get("memory_id", ""))
        if not old_id or old_id == memory_id:
            continue
        service.link_memories(
            memory_id=memory_id,
            related_id=old_id,
            relation="supersedes",
            reason="A newer part of the same file replaced this one.",
        )
        linked += 1
    return linked


def _readable_text(path: Path) -> Path:
    """Repeat the read-time safety checks the vendor reader uses."""
    if path.is_symlink():
        raise ValidationError("Symbolic links are not ingested.")
    resolved = path.resolve()
    if not resolved.is_file() or not _is_allowed_text_file(resolved) or _is_sensitive_name(resolved):
        raise ValidationError("Only allow-listed, non-sensitive text files may be ingested.")
    return resolved


def ingest_chunked_text_file(
    service: MemoryService,
    *,
    path: str | Path,
    source_label: str,
    relative_path: str,
    scope: str,
    kind: str = "source",
    sensitivity: str = "local",
    verification: str = "unverified",
    tags: Iterable[str] = (),
    chunk_chars: int = DEFAULT_CHUNK_CHARS,
    max_parts: int = DEFAULT_MAX_PARTS,
) -> dict[str, Any]:
    """Stream one large text file into independently stored parts.

    The first pass validates the whole body and hashes it; the second writes
    each part. A NUL byte or invalid UTF-8 therefore fails the file before any
    part is written. Each part records ``part``, ``parts``, ``char_start``,
    ``char_end``, its own SHA-256 and the parent SHA-256, so a citation can name
    a part without claiming it is the whole file.
    """
    _check_chunking(chunk_chars, max_parts, MAX_CHUNKED_FILE_BYTES)
    resolved = _readable_text(Path(path).expanduser())
    size = resolved.stat().st_size
    if size < 1:
        raise ValidationError("Empty files are not added to memory.")
    if size > MAX_CHUNKED_FILE_BYTES:
        raise ValidationError(f"File exceeds the chunked-ingestion cap of {MAX_CHUNKED_FILE_BYTES} bytes.")

    total_chars = parts = 0
    parent_hash = hashlib.sha256()
    try:
        with resolved.open("r", encoding="utf-8", errors="strict") as handle:
            while True:
                chunk = handle.read(chunk_chars)
                if not chunk:
                    break
                if "\x00" in chunk:
                    raise ValidationError("NUL bytes suggest this is not a plain text file.")
                encoded = chunk.encode("utf-8")
                if len(encoded) > MAX_CONTENT_BYTES:
                    raise ValidationError(f"A part exceeds the codex content cap of {MAX_CONTENT_BYTES} bytes.")
                parent_hash.update(encoded)
                total_chars += len(chunk)
                parts += 1
    except UnicodeDecodeError as exc:
        raise ValidationError("Only UTF-8 text is accepted; this file could not be decoded without loss.") from exc
    if parts == 0 or total_chars == 0:
        raise ValidationError("Whitespace-only files are not added to memory.")
    if parts > max_parts:
        raise ValidationError(f"File needs {parts} parts; max_parts is {max_parts}.")

    parent_digest = parent_hash.hexdigest()
    part_ids: list[str] = []
    chunks_created = chunks_unchanged = chunks_failed = 0
    superseded = 0
    bytes_stored = 0
    char_start = 0
    index = 0

    # Find the previous generation of this file by prefix, then key it by part
    # index. The label's ``of-NNNN`` suffix changes whenever the part count does,
    # so an exact-label lookup would miss every old part and leave it orphaned.
    prior_parts = service.find_source_prefix_records(
        prefix=f"{source_label}#part-", scope=scope
    )
    by_index: dict[int, list[dict[str, Any]]] = {}
    for old in prior_parts:
        match = re.search(r"#part-(\d{4})-of-", str(old.get("source", "")))
        if match:
            by_index.setdefault(int(match.group(1)), []).append(old)

    with resolved.open("r", encoding="utf-8", errors="strict") as handle:
        while True:
            chunk = handle.read(chunk_chars)
            if not chunk:
                break
            index += 1
            char_end = char_start + len(chunk)
            digest = content_digest(chunk)
            part_source = f"{source_label}#part-{index:04d}-of-{parts:04d}"
            previous = by_index.get(index, [])
            existing = next(
                (record for record in previous if record.get("content_hash") == digest),
                None,
            )
            if existing is not None:
                # The part itself is current, but an older generation of the same
                # file may still sit beside it under a different ``of-NNNN``
                # label. Retiring those is what makes the current part the only
                # answer to a citation, without deleting the history.
                chunks_unchanged += 1
                part_ids.append(existing["memory_id"])
                superseded += _supersede(service, existing["memory_id"], previous)
                char_start = char_end
                continue

            try:
                record = service.inscribe_memory(
                    content=chunk,
                    kind=kind,
                    source=part_source,
                    evidence_refs=[f"sha256:{digest}", f"parent:sha256:{parent_digest}"],
                    verification=verification,
                    scope=scope,
                    sensitivity=sensitivity,
                    confidence=0.5,
                    tags=list(tags),
                    metadata={
                        "origin_type": "text_file_chunk",
                        "relative_path": relative_path,
                        "part": index,
                        "parts": parts,
                        "char_start": char_start,
                        "char_end": char_end,
                        "file_bytes": size,
                        "content_sha256": digest,
                        "parent_sha256": parent_digest,
                        "chunk_chars": chunk_chars,
                        "ingestion": "chunked_utf8",
                    },
                )["record"]
            except (VeraCodexError, OSError):
                chunks_failed += 1
                char_start = char_end
                continue

            newly_stored = len(chunk.encode("utf-8"))
            superseded += _supersede(service, record["memory_id"], previous)
            chunks_created += 1
            bytes_stored += newly_stored
            part_ids.append(record["memory_id"])
            char_start = char_end

    # A file that shrank left parts with no same-index successor. The final part
    # supersedes them, so no generation is left unlinked and readable as current.
    if part_ids:
        stale = [
            old
            for prior_index, olds in by_index.items()
            if prior_index > parts
            for old in olds
        ]
        superseded += _supersede(service, part_ids[-1], stale)

    return {
        "created": chunks_created > 0,
        "unchanged": chunks_created == 0 and chunks_failed == 0,
        "source": source_label,
        "superseded": superseded,
        "parts": parts,
        "chunks_created": chunks_created,
        "chunks_unchanged": chunks_unchanged,
        "chunks_failed": chunks_failed,
        "bytes_stored": bytes_stored,
        "chars": total_chars,
        "parent_sha256": parent_digest,
        "memory_ids": part_ids,
    }


def ingest_folder(
    service: MemoryService,
    target: str | Path,
    *,
    scope: str,
    kind: str = "source",
    sensitivity: str = "local",
    verification: str = "unverified",
    tags: Iterable[str] = (),
    max_files: int = DEFAULT_MAX_FILES,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
    include_hidden: bool = False,
    exclude: Iterable[str] = (),
    dry_run: bool = False,
    chunk_over_cap: bool = False,
    chunk_chars: int = DEFAULT_CHUNK_CHARS,
    max_chunked_bytes: int = MAX_CHUNKED_FILE_BYTES,
    max_parts: int = DEFAULT_MAX_PARTS,
) -> dict[str, Any]:
    """Store every allow-listed UTF-8 file under ``target``, within budgets.

    ``max_file_bytes`` may not exceed the codex's own content cap. A larger file
    is skipped unless ``chunk_over_cap`` is set, in which case it must also fit
    ``max_chunked_bytes`` and is streamed in parts. ``max_total_bytes`` is the
    read budget for this one run, so an unchanged re-run still counts against
    it. ``exclude`` names paths relative to the root that are deliberately not
    read; each is counted under ``excluded`` rather than dropped. ``dry_run``
    performs discovery and budget accounting but writes nothing.
    """
    if not isinstance(scope, str) or not scope.strip():
        raise ValueError("scope must be a non-empty string")
    if max_files < 1:
        raise ValueError("max_files must be at least 1")
    if max_file_bytes < 1 or max_total_bytes < 1:
        raise ValueError("byte limits must be at least 1")
    if max_file_bytes > MAX_CONTENT_BYTES:
        raise ValueError(f"max_file_bytes may not exceed {MAX_CONTENT_BYTES}")
    if chunk_over_cap:
        _check_chunking(chunk_chars, max_parts, max_chunked_bytes)
        if max_chunked_bytes < max_file_bytes:
            raise ValueError("max_chunked_bytes must be at least max_file_bytes")

    records_before = int(service.status().get("records", 0))
    discovery_cap = MAX_DISCOVERY_BYTES if chunk_over_cap else max_file_bytes
    discovery = discover_text_files(
        target,
        include_hidden=include_hidden,
        exclude=exclude,
        max_files=max_files,
        max_file_bytes=discovery_cap,
    )
    skipped: dict[str, int] = dict(discovery["skipped"])
    items: list[dict[str, Any]] = []
    created = unchanged = failed = would_ingest = would_chunk = chunked_files = 0
    chunks_created = chunks_unchanged = chunks_failed = 0
    bytes_accepted = bytes_stored = 0

    for candidate in discovery["candidates"]:
        over_single_cap = candidate.size_bytes > max_file_bytes
        if over_single_cap and not chunk_over_cap:
            _note(skipped, "over_size_limit")
            items.append(
                {
                    "source": candidate.source_label,
                    "bytes": candidate.size_bytes,
                    "status": "skipped",
                    "reason": "over_size_limit",
                }
            )
            continue
        if over_single_cap and candidate.size_bytes > max_chunked_bytes:
            _note(skipped, "too_large_to_chunk")
            items.append(
                {
                    "source": candidate.source_label,
                    "bytes": candidate.size_bytes,
                    "status": "skipped",
                    "reason": "too_large_to_chunk",
                }
            )
            continue
        if bytes_accepted + candidate.size_bytes > max_total_bytes:
            _note(skipped, "total_budget")
            items.append(
                {
                    "source": candidate.source_label,
                    "bytes": candidate.size_bytes,
                    "status": "skipped",
                    "reason": "total_budget",
                }
            )
            continue

        bytes_accepted += candidate.size_bytes
        if dry_run:
            if over_single_cap:
                would_chunk += 1
                status = "would_chunk"
            else:
                would_ingest += 1
                status = "would_ingest"
            items.append(
                {
                    "source": candidate.source_label,
                    "bytes": candidate.size_bytes,
                    "status": status,
                }
            )
            continue

        if over_single_cap:
            try:
                result = ingest_chunked_text_file(
                    service,
                    path=candidate.path,
                    source_label=candidate.source_label,
                    relative_path=candidate.relative_path,
                    scope=scope,
                    kind=kind,
                    sensitivity=sensitivity,
                    verification=verification,
                    tags=tags,
                    chunk_chars=chunk_chars,
                    max_parts=max_parts,
                )
            except (VeraCodexError, OSError) as exc:
                failed += 1
                items.append(
                    {
                        "source": candidate.source_label,
                        "bytes": candidate.size_bytes,
                        "status": "failed",
                        "error": str(exc),
                        "error_type": type(exc).__name__,
                    }
                )
                continue

            chunked_files += 1
            chunks_created += result["chunks_created"]
            chunks_unchanged += result["chunks_unchanged"]
            chunks_failed += result["chunks_failed"]
            bytes_stored += result["bytes_stored"]
            if result["chunks_failed"]:
                failed += 1
                status = "chunked_partial"
            elif result["created"]:
                created += 1
                status = "chunked"
            else:
                unchanged += 1
                status = "chunked_unchanged"
            items.append(
                {
                    "source": result["source"],
                    "bytes": candidate.size_bytes,
                    "status": status,
                    "parts": result["parts"],
                    "chunks_created": result["chunks_created"],
                    "chunks_unchanged": result["chunks_unchanged"],
                    "chunks_failed": result["chunks_failed"],
                    "superseded": result["superseded"],
                    "parent_sha256": result["parent_sha256"],
                }
            )
            continue

        try:
            result = ingest_text_file(
                service,
                path=candidate.path,
                source_label=candidate.source_label,
                relative_path=candidate.relative_path,
                scope=scope,
                kind=kind,
                sensitivity=sensitivity,
                verification=verification,
                tags=list(tags),
            )
        except (VeraCodexError, OSError) as exc:
            failed += 1
            items.append(
                {
                    "source": candidate.source_label,
                    "bytes": candidate.size_bytes,
                    "status": "failed",
                    "error": str(exc),
                    "error_type": type(exc).__name__,
                }
            )
            continue

        record = result["record"]
        if result["created"]:
            created += 1
            bytes_stored += candidate.size_bytes
        else:
            unchanged += 1
        items.append(
            {
                "source": result["source"],
                "memory_id": record["memory_id"],
                "bytes": candidate.size_bytes,
                "status": "created" if result["created"] else "unchanged",
                "supersedes": len(result.get("supersedes_ids", [])),
            }
        )

    records_after = int(service.status().get("records", 0))
    return {
        "root": discovery["root_label"],
        "scope": scope,
        "dry_run": dry_run,
        "files_discovered": discovery["candidate_count"],
        "created": created,
        "unchanged": unchanged,
        "failed": failed,
        "would_ingest": would_ingest,
        "would_chunk": would_chunk,
        "chunked_files": chunked_files,
        "chunks_created": chunks_created,
        "chunks_unchanged": chunks_unchanged,
        "chunks_failed": chunks_failed,
        "skipped_by_reason": dict(sorted(skipped.items())),
        "bytes_accepted": bytes_accepted,
        "bytes_stored": bytes_stored,
        "records_before": records_before,
        "records_after": records_after,
        "limits": {
            "max_files": max_files,
            "max_file_bytes": max_file_bytes,
            "max_total_bytes": max_total_bytes,
            "include_hidden": include_hidden,
            "exclude": list(exclude),
            "chunk_over_cap": chunk_over_cap,
            "chunk_chars": chunk_chars,
            "max_chunked_bytes": max_chunked_bytes,
            "max_parts": max_parts,
        },
        "items": items,
        "note": (
            "Only allow-listed UTF-8 text is read; content is stored, never executed. "
            "A file over either byte cap is reported, not silently dropped. "
            "Oversized text can be streamed in parts; binaries and weights cannot."
        ),
    }
