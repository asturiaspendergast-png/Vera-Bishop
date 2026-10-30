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
* it declares **exclusions** — build output that the tree already regenerates,
  such as ``data/academy.json`` and ``site/index.html`` — so a rebuild does not
  pay to store the bytes the build just wrote;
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
    exclude: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "path": str(self.path),
            "scope": self.scope,
            "expected_files": self.expected_files,
            "exists": self.path.is_dir(),
            "exclude": list(self.exclude),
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
            exclude=("data/academy.json", "site/index.html"),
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


@dataclass(frozen=True)
class FamilyCost:
    """One parent file's share of the corpus, chunked parts summed."""

    parent: str
    records: int
    bytes: int
    history_records: int
    history_bytes: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "parent": self.parent,
            "records": self.records,
            "bytes": self.bytes,
            "history_records": self.history_records,
            "history_bytes": self.history_bytes,
        }


@dataclass(frozen=True)
class CorpusCost:
    """Where the bytes go, measured from the file rather than guessed.

    ``file_bytes`` is the main SQLite file, not its ``-wal`` sidecar; the
    sidecar is transient and SQLite folds it back in at checkpoint.
    """

    home: str
    file_bytes: int
    page_size: int
    pages: int
    free_pages: int
    records: int
    sources: int
    content_bytes: int
    metadata_bytes: int
    superseded_records: int
    superseded_bytes: int
    families: tuple[FamilyCost, ...] = ()

    @property
    def free_bytes(self) -> int:
        """Bytes a ``VACUUM`` could hand back, from pages marked free."""
        return self.page_size * self.free_pages

    @property
    def history_share(self) -> float:
        """Superseded content as a fraction of all stored content."""
        return self.superseded_bytes / self.content_bytes if self.content_bytes else 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "home": self.home,
            "file_bytes": self.file_bytes,
            "page_size": self.page_size,
            "pages": self.pages,
            "free_pages": self.free_pages,
            "free_bytes": self.free_bytes,
            "records": self.records,
            "sources": self.sources,
            "content_bytes": self.content_bytes,
            "metadata_bytes": self.metadata_bytes,
            "superseded_records": self.superseded_records,
            "superseded_bytes": self.superseded_bytes,
            "families": [family.as_dict() for family in self.families],
            "history_share": self.history_share,
        }


def cost(
    home: str | Path | None = None, *, scope: str = ACADEMY_SCOPE, families: int = 10
) -> CorpusCost:
    """Measure one scope of the corpus. Read-only; a missing file measures zero."""
    resolved = home_path(home)
    database = _database(resolved)
    empty = CorpusCost(str(resolved), 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    if not database.is_file():
        return empty
    try:
        with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
            page_size = int(connection.execute("PRAGMA page_size").fetchone()[0])
            pages = int(connection.execute("PRAGMA page_count").fetchone()[0])
            free_pages = int(connection.execute("PRAGMA freelist_count").fetchone()[0])
            records, content_bytes, metadata_bytes, sources = connection.execute(
                "SELECT COUNT(*), COALESCE(SUM(LENGTH(content)), 0), "
                "COALESCE(SUM(LENGTH(metadata_json)), 0), COUNT(DISTINCT source) "
                "FROM memories WHERE scope = ?",
                (scope,),
            ).fetchone()
            superseded, superseded_bytes = connection.execute(
                "SELECT COUNT(*), COALESCE(SUM(LENGTH(content)), 0) FROM memories "
                "WHERE scope = ? AND memory_id IN "
                "(SELECT related_id FROM memory_links WHERE relation = 'supersedes')",
                (scope,),
            ).fetchone()
            family_rows = connection.execute(
                "SELECT CASE WHEN source LIKE '%#part-%' "
                "THEN substr(source, 1, instr(source, '#') - 1) ELSE source END AS parent, "
                "COUNT(*), COALESCE(SUM(LENGTH(content)), 0), "
                "COALESCE(SUM(CASE WHEN memory_id IN (SELECT related_id FROM memory_links "
                "WHERE relation = 'supersedes') THEN 1 ELSE 0 END), 0), "
                "COALESCE(SUM(CASE WHEN memory_id IN (SELECT related_id FROM memory_links "
                "WHERE relation = 'supersedes') THEN LENGTH(content) ELSE 0 END), 0) "
                "FROM memories WHERE scope = ? GROUP BY parent ORDER BY 3 DESC LIMIT ?",
                (scope, families),
            ).fetchall()
    except sqlite3.Error:
        return empty
    return CorpusCost(
        home=str(resolved),
        file_bytes=database.stat().st_size,
        page_size=page_size,
        pages=pages,
        free_pages=free_pages,
        records=int(records),
        sources=int(sources),
        content_bytes=int(content_bytes),
        metadata_bytes=int(metadata_bytes),
        families=tuple(
            FamilyCost(str(parent), int(count), int(total), int(history), int(history_total))
            for parent, count, total, history, history_total in family_rows
        ),
        superseded_records=int(superseded),
        superseded_bytes=int(superseded_bytes),
    )


@dataclass(frozen=True)
class CompactResult:
    """Whether a vacuum ran, and what it changed. History is never dropped."""

    applied: bool
    reason: str = ""
    before: CorpusCost | None = None
    after: CorpusCost | None = None

    @property
    def reclaimed_bytes(self) -> int:
        if self.before is None or self.after is None:
            return 0
        return max(0, self.before.file_bytes - self.after.file_bytes)

    def as_dict(self) -> dict[str, Any]:
        return {
            "applied": self.applied,
            "reason": self.reason,
            "reclaimed_bytes": self.reclaimed_bytes,
            "before": self.before.as_dict() if self.before else None,
            "after": self.after.as_dict() if self.after else None,
        }


def compact(home: str | Path | None = None, *, scope: str = ACADEMY_SCOPE) -> CompactResult:
    """Rewrite the file without free pages. Records, including history, stay.

    Refuses a corpus that fails its ambiguity check: a vacuum is a rewrite, and
    rewriting a corpus whose citations are unresolved would bury the evidence
    behind a fresh file that looks healthy.
    """
    resolved = home_path(home)
    report = check(resolved, markers=(), scope=scope)
    if not report.ok:
        return CompactResult(
            False,
            "the corpus does not pass its check, so it was not compacted: "
            + "; ".join(report.reasons),
        )
    before = cost(resolved, scope=scope)
    if before.file_bytes == 0:
        return CompactResult(False, f"no corpus file at {resolved}")
    try:
        with sqlite3.connect(str(_database(resolved))) as connection:
            connection.execute("VACUUM")
    except sqlite3.Error as exc:
        return CompactResult(False, f"VACUUM failed: {exc}", before)
    return CompactResult(True, "", before, cost(resolved, scope=scope))


#: How many previous corpus homes stay beside the active one.
RETAINED_GENERATIONS = 1


@dataclass(frozen=True)
class RetainedCorpus:
    """One corpus home kept beside the active one, measured not assumed."""

    path: str
    records: int
    file_bytes: int
    kept: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "records": self.records,
            "file_bytes": self.file_bytes,
            "kept": self.kept,
        }


@dataclass(frozen=True)
class RetentionReport:
    """What is kept beside the active corpus, and what a prune would remove."""

    home: str
    policy: str
    active_records: int
    active_bytes: int
    active_ok: bool
    retained: tuple[RetainedCorpus, ...] = ()
    removed: tuple[str, ...] = ()
    reason: str = ""

    @property
    def prunable(self) -> tuple[str, ...]:
        return tuple(item.path for item in self.retained if not item.kept)

    def as_dict(self) -> dict[str, Any]:
        return {
            "home": self.home,
            "policy": self.policy,
            "active_records": self.active_records,
            "active_bytes": self.active_bytes,
            "active_ok": self.active_ok,
            "retained": [item.as_dict() for item in self.retained],
            "prunable": list(self.prunable),
            "removed": list(self.removed),
            "reason": self.reason,
        }


def _retained_homes(home: Path, keep: int) -> tuple[RetainedCorpus, ...]:
    """Archived generations beside ``home``, newest first, the newest kept."""
    prefix = home.name + ".prev"
    parent = home.parent
    if not parent.is_dir():
        return ()
    archives = [
        child
        for child in parent.iterdir()
        if child.is_dir() and not child.is_symlink() and child.name.startswith(prefix)
    ]
    archives.sort(key=lambda child: child.stat().st_mtime, reverse=True)
    retained = []
    for index, archive in enumerate(archives):
        records, _ = _counts(archive, ACADEMY_SCOPE)
        database = _database(archive)
        retained.append(
            RetainedCorpus(
                path=str(archive),
                records=records,
                file_bytes=database.stat().st_size if database.is_file() else 0,
                kept=index < keep,
            )
        )
    return tuple(retained)


def retention(
    home: str | Path | None = None, *, keep: int = RETAINED_GENERATIONS
) -> RetentionReport:
    """Report the active corpus and the previous generations kept beside it."""
    if keep < 0:
        raise ValueError("keep must not be negative")
    resolved = home_path(home)
    report = check(resolved, markers=())
    database = _database(resolved)
    return RetentionReport(
        home=str(resolved),
        policy=f"keep the active corpus and {keep} previous generation(s)",
        active_records=report.records,
        active_bytes=database.stat().st_size if database.is_file() else 0,
        active_ok=report.ok,
        retained=_retained_homes(resolved, keep),
    )


def prune(
    home: str | Path | None = None, *, keep: int = RETAINED_GENERATIONS
) -> RetentionReport:
    """Remove archived generations beyond ``keep``. The active home is never touched.

    Refuses while the active corpus fails its check: deleting the fallback while
    the thing it backs up is broken would remove the only copy that still
    resolves. A prunable symlink is left alone rather than followed.
    """
    import shutil

    measured = retention(home, keep=keep)
    if not measured.active_ok:
        return RetentionReport(
            home=measured.home,
            policy=measured.policy,
            active_records=measured.active_records,
            active_bytes=measured.active_bytes,
            active_ok=False,
            retained=measured.retained,
            reason="the active corpus does not pass its check; nothing was removed",
        )
    removed: list[str] = []
    for path in measured.prunable:
        target = Path(path)
        if target.is_symlink() or not target.is_dir():
            continue
        if target.resolve() == Path(measured.home).resolve():
            continue
        shutil.rmtree(target)
        removed.append(path)
    return RetentionReport(
        home=measured.home,
        policy=measured.policy,
        active_records=measured.active_records,
        active_bytes=measured.active_bytes,
        active_ok=True,
        retained=tuple(item for item in measured.retained if item.path not in removed),
        removed=tuple(removed),
    )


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
                exclude=source.exclude,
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


def _summarise_cost(measured: CorpusCost) -> None:
    print(f"cost      {measured.home}")
    print(f"  file    {measured.file_bytes:,} bytes   "
          f"{measured.pages} pages x {measured.page_size}")
    print(f"  content {measured.content_bytes:,} bytes   "
          f"metadata {measured.metadata_bytes:,} bytes")
    print(f"  history {measured.superseded_records} superseded records, "
          f"{measured.superseded_bytes:,} bytes "
          f"({measured.history_share:.1%} of content)")
    for family in measured.families:
        label = family.parent if len(family.parent) <= 72 else "…" + family.parent[-71:]
        print(f"  largest {family.bytes:>10,} bytes  {family.records:>4} records "
              f"({family.history_records} superseded, {family.history_bytes:,} bytes)  "
              f"{label}")
    print(f"  free    {measured.free_bytes:,} bytes in {measured.free_pages} pages")


def _summarise_retention(measured: RetentionReport) -> None:
    print(f"retention {measured.home}")
    print(f"  policy   {measured.policy}")
    state = "" if measured.active_ok else "   (INCOMPLETE)"
    print(f"  active   {measured.active_records} records, {measured.active_bytes:,} bytes{state}")
    if not measured.retained:
        print("  kept     none")
    for item in measured.retained:
        print(f"  kept     {item.path}  {item.records} records, {item.file_bytes:,} bytes")
    if measured.removed:
        print(f"  removed  {len(measured.removed)} generation(s)")
    if measured.reason:
        print(f"  reason   {measured.reason}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="vera-corpus",
        description="Check or rebuild the QAZ academy corpus at a durable location.",
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="verify the corpus (default)")
    action.add_argument("--rebuild", action="store_true", help="ingest the declared sources, then check")
    action.add_argument("--cost", action="store_true", help="measure the file: content, history, free pages")
    action.add_argument("--compact", action="store_true", help="vacuum a corpus that passes its check")
    action.add_argument("--retention", action="store_true", help="list the previous generations kept beside the corpus")
    action.add_argument("--prune", action="store_true", help="remove previous generations beyond the retention policy")
    parser.add_argument("--home", help=f"corpus directory (default: ${HOME_ENV} or {DEFAULT_HOME})")
    parser.add_argument("--dry-run", action="store_true", help="with --rebuild: list sources, write nothing")
    parser.add_argument("--json", action="store_true", help="print the raw report")
    args = parser.parse_args(argv)

    declared = sources()
    results: list[SourceResult] = []
    measured: CorpusCost | None = None
    vacuumed: CompactResult | None = None
    retained: RetentionReport | None = None
    if args.rebuild:
        results, report = rebuild(declared, home=args.home, dry_run=args.dry_run)
    else:
        report = check(args.home)
        if args.cost:
            measured = cost(args.home)
        elif args.compact:
            vacuumed = compact(args.home)
            measured = vacuumed.after or vacuumed.before
        elif args.prune:
            retained = prune(args.home)
        elif args.retention:
            retained = retention(args.home)

    if args.json:
        print(json.dumps(
            {"sources": [source.as_dict() for source in declared],
             "results": [result.as_dict() for result in results],
             "corpus": report.as_dict(),
             "cost": measured.as_dict() if measured else None,
             "compaction": vacuumed.as_dict() if vacuumed else None,
             "retention": retained.as_dict() if retained else None},
            indent=2, sort_keys=True,
        ))
    else:
        _summarise(results, report)
        if measured is not None:
            _summarise_cost(measured)
        if vacuumed is not None:
            if vacuumed.applied and vacuumed.before and vacuumed.after:
                print(f"compacted {vacuumed.before.file_bytes:,} -> "
                      f"{vacuumed.after.file_bytes:,} bytes "
                      f"(reclaimed {vacuumed.reclaimed_bytes:,})")
            else:
                print(f"not compacted: {vacuumed.reason}", file=sys.stderr)
        if retained is not None:
            _summarise_retention(retained)

    if any(result.status in {"missing", "error"} for result in results):
        return 2
    if vacuumed is not None and not vacuumed.applied:
        return 1
    if retained is not None and retained.reason:
        return 1
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
