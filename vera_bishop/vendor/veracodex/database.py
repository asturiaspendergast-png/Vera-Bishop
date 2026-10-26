"""SQLite persistence with atomic writes and explicit versioned schema."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .domain import utc_now
from .errors import SchemaVersionError

SCHEMA_VERSION = 1

_SCHEMA = r"""
CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memories (
    memory_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    relevant_at TEXT,
    updated_at TEXT NOT NULL,
    source TEXT NOT NULL,
    evidence_refs_json TEXT NOT NULL,
    verification TEXT NOT NULL,
    scope TEXT NOT NULL,
    sensitivity TEXT NOT NULL,
    confidence REAL NOT NULL CHECK(confidence >= 0.0 AND confidence <= 1.0),
    tags_json TEXT NOT NULL,
    expires_at TEXT,
    review_at TEXT,
    metadata_json TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision >= 1)
);
CREATE INDEX IF NOT EXISTS idx_memories_kind_scope ON memories(kind, scope);
CREATE INDEX IF NOT EXISTS idx_memories_created_at ON memories(created_at);
CREATE INDEX IF NOT EXISTS idx_memories_hash ON memories(content_hash);

CREATE TABLE IF NOT EXISTS memory_links (
    memory_id TEXT NOT NULL REFERENCES memories(memory_id) ON DELETE CASCADE,
    related_id TEXT NOT NULL REFERENCES memories(memory_id) ON DELETE CASCADE,
    relation TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    PRIMARY KEY(memory_id, related_id, relation),
    CHECK(memory_id <> related_id)
);
CREATE INDEX IF NOT EXISTS idx_memory_links_relation ON memory_links(relation);

CREATE TABLE IF NOT EXISTS memory_revisions (
    revision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_id TEXT NOT NULL REFERENCES memories(memory_id) ON DELETE CASCADE,
    revision_number INTEGER NOT NULL,
    snapshot_json TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(memory_id, revision_number)
);

CREATE TABLE IF NOT EXISTS audit_events (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    subject_id TEXT,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_events_created_at ON audit_events(created_at);

CREATE TABLE IF NOT EXISTS mobius_state (
    singleton_id INTEGER PRIMARY KEY CHECK(singleton_id = 1),
    cycle_count INTEGER NOT NULL DEFAULT 0,
    orientation TEXT NOT NULL CHECK(orientation IN ('forward', 'reverse')),
    cursor_id TEXT,
    last_query_hash TEXT,
    last_result_ids_json TEXT NOT NULL DEFAULT '[]',
    last_review_ids_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mobius_cycles (
    cycle_number INTEGER PRIMARY KEY,
    starting_orientation TEXT NOT NULL,
    next_orientation TEXT NOT NULL,
    query_text TEXT NOT NULL,
    query_hash TEXT NOT NULL,
    result_ids_json TEXT NOT NULL,
    review_ids_json TEXT NOT NULL,
    cursor_before TEXT,
    cursor_after TEXT,
    records_scanned INTEGER NOT NULL,
    elapsed_ms REAL NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mana_events (
    mana_id INTEGER PRIMARY KEY AUTOINCREMENT,
    spell_name TEXT NOT NULL,
    estimated_json TEXT NOT NULL,
    allowed INTEGER NOT NULL,
    actual_elapsed_ms REAL NOT NULL DEFAULT 0,
    reported_bytes_written INTEGER NOT NULL DEFAULT 0,
    records_scanned INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    error_type TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mana_events_created_at ON mana_events(created_at);
"""


class Database:
    def __init__(self, home: str | Path | None = None):
        if home is None:
            root = os.environ.get("VERA_CODEX_HOME")
            home = Path(root).expanduser() if root else Path.home() / ".vera_codex"
        self.home = Path(home).expanduser().resolve()
        self.db_path = self.home / "codex.sqlite3"

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        self.home.mkdir(parents=True, exist_ok=True)
        try:
            self.home.chmod(0o700)
        except OSError:
            pass
        connection = sqlite3.connect(self.db_path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
            except Exception:
                connection.rollback()
                raise
            else:
                connection.commit()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(_SCHEMA)
            row = connection.execute(
                "SELECT value FROM schema_meta WHERE key = 'schema_version'"
            ).fetchone()
            if row is None:
                connection.execute(
                    "INSERT INTO schema_meta(key, value) VALUES('schema_version', ?)",
                    (str(SCHEMA_VERSION),),
                )
                connection.execute(
                    "INSERT OR IGNORE INTO mobius_state(singleton_id, cycle_count, orientation, updated_at) "
                    "VALUES(1, 0, 'forward', ?)",
                    (utc_now(),),
                )
                connection.commit()
            else:
                version = int(row["value"])
                if version > SCHEMA_VERSION:
                    raise SchemaVersionError(
                        f"Database schema {version} is newer than this program supports ({SCHEMA_VERSION})."
                    )
                if version < SCHEMA_VERSION:
                    raise SchemaVersionError(
                        f"Database schema {version} requires a migration to {SCHEMA_VERSION}; no automatic migration was run."
                    )
            try:
                self.db_path.chmod(0o600)
            except OSError:
                pass

    def append_audit(
        self,
        connection: sqlite3.Connection,
        event_type: str,
        subject_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        connection.execute(
            "INSERT INTO audit_events(event_type, subject_id, details_json, created_at) VALUES(?, ?, ?, ?)",
            (event_type, subject_id, json.dumps(details or {}, ensure_ascii=False, sort_keys=True), utc_now()),
        )

    def log_mana(
        self,
        spell_name: str,
        estimated: dict[str, int],
        allowed: bool,
        elapsed_ms: float = 0.0,
        reported_bytes_written: int = 0,
        records_scanned: int = 0,
        status: str = "ok",
        error_type: str | None = None,
    ) -> None:
        with self.transaction() as connection:
            connection.execute(
                "INSERT INTO mana_events(spell_name, estimated_json, allowed, actual_elapsed_ms, "
                "reported_bytes_written, records_scanned, status, error_type, created_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    spell_name,
                    json.dumps(estimated, sort_keys=True),
                    1 if allowed else 0,
                    max(0.0, float(elapsed_ms)),
                    max(0, int(reported_bytes_written)),
                    max(0, int(records_scanned)),
                    status,
                    error_type,
                    utc_now(),
                ),
            )
