"""Teach Vera a folder: bounded, local, text-only ingestion.

    python -m vera_bishop.tools.ingest path/to/folder --scope qaz-academy

Only allow-listed UTF-8 text is read. Nothing is executed and no network is
used. The command prints one JSON report; a file that does not fit a byte cap
appears in ``skipped_by_reason`` instead of disappearing. Exit status is 0
when every accepted file was stored or already unchanged, 1 when at least one
file failed to read, and 2 when the folder itself could not be scanned.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from ..branches.memory.codex_bridge import CodexBridge
from ..branches.memory.ingestion import (
    DEFAULT_CHUNK_CHARS,
    DEFAULT_MAX_FILE_BYTES,
    DEFAULT_MAX_FILES,
    DEFAULT_MAX_PARTS,
    DEFAULT_MAX_TOTAL_BYTES,
    MAX_CHUNKED_FILE_BYTES,
)
from ..vendor.veracodex.errors import VeraCodexError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vera-ingest",
        description="Store allow-listed UTF-8 text files in Vera's codex. Content is never executed.",
    )
    parser.add_argument("path", help="File or directory to read")
    parser.add_argument("--home", help="Codex home (default: the codex's own default)")
    parser.add_argument(
        "--scope",
        default=None,
        help="Memory scope (default: the bridge's scope, vera-bishop)",
    )
    parser.add_argument("--kind", default="source", help="Memory kind recorded for each file")
    parser.add_argument("--tag", action="append", default=[], help="Tag to add to every record")
    parser.add_argument("--include-hidden", action="store_true", help="Include dot-files and dot-directories")
    parser.add_argument("--dry-run", action="store_true", help="Discover and budget, write nothing")
    parser.add_argument("--max-files", type=int, default=DEFAULT_MAX_FILES)
    parser.add_argument("--max-file-bytes", type=int, default=DEFAULT_MAX_FILE_BYTES)
    parser.add_argument("--max-total-bytes", type=int, default=DEFAULT_MAX_TOTAL_BYTES)
    parser.add_argument(
        "--chunk-over-cap",
        action="store_true",
        help="Stream a text file over --max-file-bytes in parts instead of skipping it",
    )
    parser.add_argument("--chunk-chars", type=int, default=DEFAULT_CHUNK_CHARS)
    parser.add_argument("--max-chunked-bytes", type=int, default=MAX_CHUNKED_FILE_BYTES)
    parser.add_argument("--max-parts", type=int, default=DEFAULT_MAX_PARTS)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        bridge = CodexBridge(args.home)
        report: dict[str, Any] = bridge.ingest_folder(
            args.path,
            scope=args.scope,
            kind=args.kind,
            tags=args.tag,
            include_hidden=args.include_hidden,
            dry_run=args.dry_run,
            max_files=args.max_files,
            max_file_bytes=args.max_file_bytes,
            max_total_bytes=args.max_total_bytes,
            chunk_over_cap=args.chunk_over_cap,
            chunk_chars=args.chunk_chars,
            max_chunked_bytes=args.max_chunked_bytes,
            max_parts=args.max_parts,
        )
    except (VeraCodexError, ValueError, OSError) as exc:
        print(f"vera-ingest: {exc}", file=sys.stderr)
        return 2

    report["home"] = str(args.home) if args.home else None
    print(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
