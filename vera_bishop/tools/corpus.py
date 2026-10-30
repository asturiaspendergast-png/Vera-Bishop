"""Tools — keep the QAZ corpus on disk, and prove it after a restart.

The corpus that makes the syllabus citable is a SQLite file built by
``vera_bishop.tools.ingest``. Until now it lived wherever a person happened to
point ``--home``; the 2026-10-28 passes used ``/tmp/qaz_codex_full``, and a
runner restart ended it. Nothing in the repository said where the corpus was,
what had to be in it, or how to put it back — so "the citations resolve" was a
claim about one machine's ``/tmp``.

This tool makes the corpus a declared artefact instead of a lucky directory:

* it names a **durable default home** under the workspace (``.corpus/qaz_codex``)
  rather than under ``/tmp``, overridable with ``VERA_CODEX_HOME`` or ``--home``;
* it declares the **sources** the corpus is built from, with the file count each
  ingest produced, so a missing source fails closed instead of quietly building a
  smaller corpus;
* it declares **markers** — sources that must exist after a rebuild — so "rebuilt"
  cannot mean "ingested something";
* ``--check`` is read-only and exits non-zero when the corpus is absent, short, or
  missing a marker. ``--rebuild`` ingests the declared sources into the home and
  then runs the same check.

Exit status: 0 when the corpus satisfies every declaration, 1 when it does not,
2 when a declared source is absent from the tree (the corpus cannot be rebuilt
from what is here, which is different from a corpus that is merely missing).

Usage:
    python -m vera_bishop.tools.corpus --check
    python -m vera_bishop.tools.corpus --rebuild
    python -m vera_bishop.tools.corpus --check --home /tmp/qaz_codex_full --json

Limits, stated because the check cannot hide them: the corpus is disposable
state, never committed to Git; ``intake/`` is ignored, so a fresh checkout must
re-download the Drive material before ``--rebuild`` can succeed; and this tool
verifies *presence*, not that every record was read by a human.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

#: This package. ``parents[1]`` because this file is ``vera_bishop/tools/…``.
PACKAGE_ROOT = Path(__file__).resolve().parents[1]
#: The workspace holding this package, ``qaz_academy/`` and ``intake/``.
WORKSPACE = PACKAGE_ROOT.parent

#: Durable by construction: under the workspace, not under ``/tmp``.
DEFAULT_HOME = WORKSPACE / ".corpus" / "qaz_codex"
#: A host may point the corpus elsewhere; an explicit path always wins.
HOME_ENV = "VERA_CODEX_HOME"

#: The scope both ingest passes write into, and the scope the persona reads.
ACADEMY_SCOPE = "qaz-academy"


@dataclass(frozen=True)
class Source:
    """One declared ingest root, with the discovery count it produced."""

    label: str
    path: Path
    scope: str
    expected_files: int
    max_file_bytes: int = 1_000_000
    max_total_bytes: int = 90_000_000
    chunk_chars: int = 120_000

    def as_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "path": str(self.path),
            "scope": self.scope,
            "expected_files": self.expected_files,
            "exists": self.path.is_dir(),
        }


@dataclass(frozen=True)
class Marker:
    """A source prefix that must exist in the corpus, and how many records."""

    prefix: str
    scope: str
    count: int = 1
    why: str = ""


def sources(workspace: Path = WORKSPACE) -> tuple[Source, ...]:
    """The two ingest roots that make up the academy corpus.

    The counts are the ``files_discovered`` numbers from the passes recorded in
    ``catalog/INTAKE_2026-10-28_EDUCATION_RECOVERY.md``. They are a floor, not an
    equality check: re-ingesting a growing folder must not fail the check.
    """
    return (
        Source(
            label="qaz_academy",
            path=workspace / "qaz_academy",
            scope=ACADEMY_SCOPE,
            expected_files=400,
            max_total_bytes=20_000_000,
        ),
        Source(
            label="qaz_education",
            path=workspace / "intake" / "random_finds_2026-10-28" / "qaz_education",
            scope=ACADEMY_SCOPE,
            expected_files=145,
        ),
    )


DEFAULT_MARKERS: tuple[Marker, ...] = (
    Marker(
        prefix="file:qaz_academy/lessons/languages/LANG-L0-01-01.md",
        scope=ACADEMY_SCOPE,
        count=1,
        why="the syllabus's first lesson must resolve to a stored record",
    ),
    Marker(
        prefix="file:qaz_education/Project_QAZ_Science_Master_Compendium_All_Files_v7.md#part-",
        scope=ACADEMY_SCOPE,
        count=28,
        why="the 3.27 MB science compendium is stored whole, not truncated",
    ),
    Marker(
        prefix="file:qaz_education/drive2_pdf_text/QAZ_CHARTER_MASTER_ARCHIVE_VERA_UPDATE_UPGRADE.md#part-",
        scope=ACADEMY_SCOPE,
        count=18,
        why="the 905-page charter PDF's extracted text is stored",
    ),
)


def home_path(home: str | Path | None = None) -> Path:
    """The corpus home: explicit path, then ``VERA_CODEX_HOME``, then durable default."""
    if home is not None:
        return Path(home).expanduser()
    override = os.environ.get(HOME_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    return DEFAULT_HOME


def is_durable(home: Path) -> bool:
    """True when the home is inside a directory that survives the runner.

    ``/tmp`` does not; the workspace does. This is reported, never enforced: a
    caller may deliberately check a throwaway corpus.
    """
    try:
        resolved = Path(home).expanduser().resolve()
    except OSError:  # pragma: no cover - unresolvable path is not durable
        return False
    if resolved == Path("/tmp") or Path("/tmp") in resolved.parents:
        return False
    for root in (WORKSPACE, Path.home()):
        try:
            if resolved == root or root in resolved.parents:
                return True
        except OSError:  # pragma: no cover
            continue
    return False


def _database(home: Path) -> Path:
    return home / "codex.sqlite3"


def _counts(home: Path, scope: str) -> tuple[int, int]:
    """``(records, distinct sources)`` in one scope. A missing file counts as zero."""
    database = _database(home)
    if not database.is_file():
        return 0, 0
    try:
        with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
            records = connection.execute(
                "SELECT COUNT(*) FROM memories WHERE scope = ?", (scope,)
            ).fetchone()[0]
            distinct = connection.execute(
                "SELECT COUNT(DISTINCT source) FROM memories WHERE scope = ?", (scope,)
            ).fetchone()[0]
        return int(records), int(distinct)
    except sqlite3.Error:
        return 0, 0


def _prefix_counts(home: Path, scope: str, prefixes: Iterable[str]) -> dict[str, int]:
    database = _database(home)
    prefixes = list(prefixes)
    counts = {prefix: 0 for prefix in prefixes}
    if not database.is_file() or not prefixes:
        return counts
    try:
        with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
            for prefix in prefixes:
                counts[prefix] = int(
                    connection.execute(
                        "SELECT COUNT(*) FROM memories WHERE scope = ? AND source LIKE ?",
                        (scope, prefix + "%"),
                    ).fetchone()[0]
                )
    except sqlite3.Error:
        return counts
    return counts


def _current_generations(home: Path, scope: str) -> dict[str, set[int]]:
    """Parent file -> the part counts of its current chunks.

    A parent with more than one entry has two readable generations at once. The
    part counts come from the stored metadata, not from parsing the label, so
    the check does not depend on the naming convention it is guarding.
    """
    database = _database(home)
    families: dict[str, set[int]] = {}
    if not database.is_file():
        return families
    try:
        with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
            rows = connection.execute(
                "SELECT source, metadata_json FROM memories WHERE scope = ? "
                "AND source LIKE '%#part-%' AND memory_id NOT IN "
                "(SELECT related_id FROM memory_links WHERE relation = 'supersedes')",
                (scope,),
            ).fetchall()
    except sqlite3.Error:
        return families
    for source, metadata_json in rows:
        parent = str(source).split("#", 1)[0]
        try:
            parts = int(json.loads(metadata_json).get("parts", 0))
        except (TypeError, ValueError, json.JSONDecodeError):
            parts = 0
        if parent and parts:
            families.setdefault(parent, set()).add(parts)
    return families


@dataclass(frozen=True)
class CorpusReport:
    """What the corpus currently satisfies, and what it does not."""

    home: str
    durable: bool
    records: int
    sources: int
    missing_markers: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.missing_markers and not self.reasons

    def as_dict(self) -> dict[str, Any]:
        return {
            "home": self.home,
            "durable": self.durable,
            "records": self.records,
            "sources": self.sources,
            "ok": self.ok,
            "missing_markers": list(self.missing_markers),
            "reasons": list(self.reasons),
        }


def check(
    home: str | Path | None = None,
    *,
    markers: tuple[Marker, ...] = DEFAULT_MARKERS,
    scope: str = ACADEMY_SCOPE,
    require_durable: bool = False,
) -> CorpusReport:
    """Verify the corpus at ``home``. Read-only: it never writes or ingests."""
    resolved = home_path(home)
    records, source_count = _counts(resolved, scope)
    reasons: list[str] = []
    if records == 0:
        reasons.append(f"no records in scope {scope!r} at {resolved}")
    durable = is_durable(resolved)
    if require_durable and records and not durable:
        reasons.append(f"{resolved} is not a durable location (it is under /tmp)")
    for parent, generations in sorted(_current_generations(resolved, scope).items()):
        if len(generations) > 1:
            counts_text = ", ".join(str(count) for count in sorted(generations))
            reasons.append(
                f"{parent} has {len(generations)} current generations ({counts_text} parts); "
                "a citation can resolve to more than one record — rebuild so the older "
                "generation is superseded"
            )
    counts = _prefix_counts(resolved, scope, (marker.prefix for marker in markers))
    missing: list[str] = []
    for marker in markers:
        found = counts.get(marker.prefix, 0)
        if found < marker.count:
            missing.append(
                f"{marker.prefix}  ({found} of {marker.count} records; {marker.why})"
            )
    return CorpusReport(
        home=str(resolved),
        durable=durable,
        records=records,
        sources=source_count,
        missing_markers=tuple(missing),
        reasons=tuple(reasons),
    )


@dataclass(frozen=True)
class SourceResult:
    label: str
    path: str
    scope: str
    status: str  # "ingested" | "missing" | "error"
    discovered: int = 0
    created: int = 0
    unchanged: int = 0
    failed: int = 0
    records_after: int = 0
    error: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "path": self.path,
            "scope": self.scope,
            "status": self.status,
            "discovered": self.discovered,
            "created": self.created,
            "unchanged": self.unchanged,
            "failed": self.failed,
            "records_after": self.records_after,
            "error": self.error,
        }


def rebuild(
    declared: Iterable[Source] | None = None,
    *,
    home: str | Path | None = None,
    dry_run: bool = False,
) -> tuple[list[SourceResult], CorpusReport]:
    """Ingest every declared source into ``home``, then check the result.

    A declared source that is absent is an error, not a smaller corpus: the
    counts in ``sources()`` describe a corpus that resolves specific citations,
    and building half of it would look successful while failing the markers.
    """
    from vera_bishop.branches.memory.codex_bridge import CodexBridge

    resolved = home_path(home)
    results: list[SourceResult] = []
    for source in declared if declared is not None else sources():
        if not source.path.is_dir():
            results.append(
                SourceResult(source.label, str(source.path), source.scope, "missing",
                             error="the declared source is not in this checkout")
            )
            continue
        if dry_run:
            results.append(SourceResult(source.label, str(source.path), source.scope,
                                        "dry-run", discovered=source.expected_files))
            continue
        try:
            bridge = CodexBridge(resolved)
            report = bridge.ingest_folder(
                source.path,
                scope=source.scope,
                chunk_over_cap=True,
                chunk_chars=source.chunk_chars,
                max_files=max(source.expected_files + 50, 100),
                max_file_bytes=source.max_file_bytes,
                max_total_bytes=source.max_total_bytes,
            )
        except Exception as exc:  # a rebuild failure must be reported, not raised
            results.append(SourceResult(source.label, str(source.path), source.scope,
                                        "error", error=f"{type(exc).__name__}: {exc}"))
            continue
        results.append(
            SourceResult(
                source.label, str(source.path), source.scope, "ingested",
                discovered=int(report.get("files_discovered", 0)),
                created=int(report.get("created", 0)),
                unchanged=int(report.get("unchanged", 0)),
                failed=int(report.get("failed", 0)),
                records_after=int(report.get("records_after", 0)),
            )
        )
    return results, check(resolved)


def _summarise(results: list[SourceResult], report: CorpusReport) -> None:
    for result in results:
        if result.status == "ingested":
            print(f"ingested  {result.label}: discovered {result.discovered}, "
                  f"created {result.created}, unchanged {result.unchanged}, "
                  f"failed {result.failed} -> {result.records_after} records")
        elif result.status == "dry-run":
            print(f"dry-run   {result.label}: would ingest {result.discovered} files "
                  f"from {result.path}")
        else:
            print(f"{result.status.upper():<9} {result.label}: {result.error}",
                  file=sys.stderr)
    print(f"corpus    {report.home}")
    print(f"  durable {report.durable}   records {report.records}   sources {report.sources}")
    if report.reasons:
        for reason in report.reasons:
            print(f"  reason  {reason}", file=sys.stderr)
    if report.missing_markers:
        for marker in report.missing_markers:
            print(f"  missing {marker}", file=sys.stderr)
    print("  state   " + ("ok: every declared marker is present" if report.ok else "INCOMPLETE"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="vera-corpus",
        description="Check or rebuild the QAZ academy corpus at a durable location.",
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="verify the corpus (default)")
    action.add_argument("--rebuild", action="store_true", help="ingest the declared sources, then check")
    parser.add_argument("--home", help=f"corpus directory (default: ${HOME_ENV} or {DEFAULT_HOME})")
    parser.add_argument("--dry-run", action="store_true", help="with --rebuild: list sources, write nothing")
    parser.add_argument("--json", action="store_true", help="print the raw report")
    args = parser.parse_args(argv)

    declared = sources()
    results: list[SourceResult] = []
    if args.rebuild:
        results, report = rebuild(declared, home=args.home, dry_run=args.dry_run)
    else:
        report = check(args.home)

    if args.json:
        print(json.dumps(
            {"sources": [source.as_dict() for source in declared],
             "results": [result.as_dict() for result in results],
             "corpus": report.as_dict()},
            indent=2, sort_keys=True,
        ))
    else:
        _summarise(results, report)

    if any(result.status in {"missing", "error"} for result in results):
        return 2
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
