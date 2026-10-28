"""Trunk — the tick's commit journal.

A tick writes ten files: causal evidence, the body, the memory lifecycle,
reinforcement, adaptation, association, contradictions, consolidation, the
intention ledger and the point ledger. Each file is written atomically on its
own, but the *set* is not atomic: a crash between two renames leaves the stores
at different ticks. The body could say tick 41 happened while the lifecycle
file still described tick 40, and that tick's memory records were gone even
though the body had already committed to it.

The journal closes that window with one extra file and one rule:

1. **stage** — render every store's next content into ``tick.json.tmp`` and
   rename it to ``tick.json`` (with an fsync before the rename). This single
   rename is the commit point of the whole tick.
2. **apply** — write each store file from the staged text.
3. **clear** — unlink ``tick.json`` after the last file lands.

Crash behaviour, stated so it can be tested:

* before (1): no journal and every store still at the previous tick. The tick
  did not happen, and the body agrees.
* during (2): ``tick.json`` exists. :meth:`TickJournal.recover` writes every
  store from it, so the whole set lands at the staged tick on the next start.
* after (3): every store is at the tick and no journal remains.

Applying the same journal twice is a no-op: each entry is a full snapshot, not
a delta. The bytes written are exactly the bytes each store's own ``save``
would write — same ``json.dumps`` arguments — so an existing byte-identity test
on ``causal.json`` keeps meaning what it meant.

What is deliberately *not* journaled: the Codex database. It is the evidence
ledger and its own engine commits each record transactionally; a journal that
tried to stage a SQLite file would be copying a database that is still open.
The tick's JSON stores are the set this module makes atomic, and the boundary
is stated in the docs rather than implied.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

JOURNAL_NAME = "tick.json"
FORMAT_VERSION = 1

#: A tick has ten stores today. The cap is a guard against a corrupt file
#: asking the runtime to write an unbounded number of paths.
MAX_ENTRIES = 24


class JournalError(ValueError):
    """The journal is unreadable, from another version, or names a bad path."""


@dataclass
class JournalReport:
    """What one stage, apply or recovery actually did."""

    tick: int = 0
    entries: list[str] = field(default_factory=list)
    applied: list[str] = field(default_factory=list)
    cleared: bool = False
    ok: bool = True
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "tick": self.tick,
            "entries": list(self.entries),
            "applied": list(self.applied),
            "cleared": self.cleared,
            "ok": self.ok,
            "error": self.error,
        }


def _dump(payload: Mapping[str, Any]) -> str:
    """The one serialisation every store and this journal share."""
    return json.dumps(dict(payload), indent=1, sort_keys=True, ensure_ascii=False)


def _atomic_write(target: Path, text: str, *, sync: bool = False) -> None:
    """Write ``text`` to ``target`` by rename, never in place."""
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    with open(temporary, "w", encoding="utf-8") as handle:
        handle.write(text)
        if sync:
            handle.flush()
            os.fsync(handle.fileno())
    os.replace(temporary, target)


class TickJournal:
    """One tick, staged as a single file, applied as a set."""

    def __init__(self, home: str | Path | None = None) -> None:
        self.home = Path(home) if home else None
        self.last: JournalReport = JournalReport()

    # ------------------------------------------------------------------ paths
    @property
    def path(self) -> Path | None:
        return (self.home / JOURNAL_NAME) if self.home is not None else None

    def enabled(self) -> bool:
        return self.home is not None

    # ------------------------------------------------------------------ stage
    def stage(self, tick: int, entries: Mapping[str, Mapping[str, Any]]) -> Path | None:
        """Commit ``tick``'s store contents in one rename.

        ``entries`` maps a bare file name (``body.json``) to that store's own
        payload — the same dict its ``save`` passes to ``json.dumps``. The
        render happens here, so a caller cannot hand in pre-formatted text that
        disagrees with the store's format.
        """
        if not self.enabled():
            return None
        if len(entries) > MAX_ENTRIES:
            raise JournalError(f"too many stores in one tick: {len(entries)}")
        rendered: dict[str, str] = {}
        for name, payload in entries.items():
            self._check_name(name)
            rendered[name] = _dump(payload)
        body = {
            "version": FORMAT_VERSION,
            "tick": int(tick),
            "entries": rendered,
        }
        target = self.path
        assert target is not None
        _atomic_write(target, json.dumps(body, indent=1, sort_keys=True, ensure_ascii=False),
                      sync=True)
        self.last = JournalReport(tick=int(tick), entries=sorted(rendered))
        return target

    # ------------------------------------------------------------------ apply
    def read(self) -> dict[str, Any]:
        """The staged journal, or an empty mapping when there is none."""
        target = self.path
        if target is None or not target.is_file():
            return {}
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise JournalError(f"journal is unreadable: {exc}") from exc
        if not isinstance(data, dict):
            raise JournalError("journal is not an object")
        if int(data.get("version", 0)) != FORMAT_VERSION:
            raise JournalError(f"unsupported journal format {data.get('version')!r}")
        entries = data.get("entries", {})
        if not isinstance(entries, dict) or len(entries) > MAX_ENTRIES:
            raise JournalError("journal entries are not a small mapping")
        for name, payload in entries.items():
            self._check_name(str(name))
            if not isinstance(payload, str):
                raise JournalError(f"journal entry {name!r} is not rendered text")
        return data

    def apply(self, *, before_write: Callable[[str], None] | None = None) -> JournalReport:
        """Write every staged store, then clear the journal.

        ``before_write`` exists for the crash tests and the commit probe: it is
        called immediately before each file write, so a test can raise from it
        and leave a half-applied tick exactly where a real crash would.
        """
        data = self.read()
        if not data:
            self.last = JournalReport(ok=True)
            return self.last
        tick = int(data.get("tick", 0))
        entries = data.get("entries", {})
        applied: list[str] = []
        assert self.home is not None
        for name in sorted(entries):
            if before_write is not None:
                before_write(name)
            _atomic_write(self.home / name, entries[name])
            applied.append(name)
        target = self.path
        assert target is not None
        try:
            target.unlink()
        except FileNotFoundError:  # pragma: no cover - defensive
            pass
        self.last = JournalReport(tick=tick, entries=sorted(entries),
                                  applied=applied, cleared=True, ok=True)
        return self.last

    # --------------------------------------------------------------- recovery
    def recover(self) -> JournalReport:
        """Apply a journal left by a crash. Never guesses at a bad file."""
        target = self.path
        if target is None or not target.is_file():
            self.last = JournalReport(ok=True)
            return self.last
        try:
            return self.apply()
        except (JournalError, OSError) as exc:
            # Leave the journal in place: a file that cannot be read is
            # evidence, and silently deleting it would hide the lost tick.
            self.last = JournalReport(ok=False, error=str(exc))
            return self.last

    def clear(self) -> bool:
        """Remove the journal without applying it. Used only by tests."""
        target = self.path
        if target is None or not target.is_file():
            return False
        target.unlink()
        return True

    # ------------------------------------------------------------ validation
    @staticmethod
    def _check_name(name: str) -> None:
        if not name.endswith(".json") or Path(name).name != name or name in (".", ".."):
            raise JournalError(f"journal entry name {name!r} is not a bare .json file")
        if name == JOURNAL_NAME:
            raise JournalError("the journal cannot be one of its own entries")
