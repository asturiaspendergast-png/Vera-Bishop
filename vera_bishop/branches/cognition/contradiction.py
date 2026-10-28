"""Cognition — contradictions that stay open until the world agrees twice.

Recovered module 108 records conflicts with wall-clock timestamps and a rich
resolution vocabulary. This is the behaviour rewritten natively for one job:
when the Möbius return pass disagrees with the forward pass, the claim is held
open, she refuses to act on it, and it closes only after ``resolve_after``
consecutive verified traversals — not because time passed, and not because a
later single observation happened to agree.

No wall clock, no threads. The log is a function of (verdict, tick), the same
tick is applied once, and a re-run or a restart cannot double-count a conflict.
The original module is not imported; it stays in ``archive_extract`` as the
reference and is exercised by ``tools/recovery_smoke.py``.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

from .mobius import ClaimStatus, Verdict

SAVE_NAME = "contradictions.json"
FORMAT_VERSION = 1
DEFAULT_RESOLVE_AFTER = 2

#: Open conflicts are evidence, not cache, so they are not evicted silently.
#: The bound exists to keep a pathological circuit from growing without limit;
#: overflow is counted and reported, never disguised.
DEFAULT_MAX_OPEN = 64


@dataclass
class Conflict:
    """One claim the strip saw two ways."""

    claim: str
    opened_tick: int
    last_tick: int
    count: int = 1
    forward: bool = False
    reverse: bool = False
    agreements: int = 0
    closed_tick: int | None = None

    @property
    def open(self) -> bool:
        return self.closed_tick is None

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim": self.claim,
            "opened_tick": self.opened_tick,
            "last_tick": self.last_tick,
            "count": self.count,
            "forward": self.forward,
            "reverse": self.reverse,
            "agreements": self.agreements,
            "closed_tick": self.closed_tick,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Conflict":
        return cls(
            claim=str(data["claim"]),
            opened_tick=int(data["opened_tick"]),
            last_tick=int(data["last_tick"]),
            count=int(data.get("count", 1)),
            forward=bool(data.get("forward", False)),
            reverse=bool(data.get("reverse", False)),
            agreements=int(data.get("agreements", 0)),
            closed_tick=(None if data.get("closed_tick") is None
                         else int(data["closed_tick"])),
        )


class ContradictionLog:
    """Open claims, and the history of the ones that were settled."""

    def __init__(
        self,
        *,
        path: str | Path | None = None,
        resolve_after: int = DEFAULT_RESOLVE_AFTER,
        max_open: int = DEFAULT_MAX_OPEN,
    ) -> None:
        self.path = Path(path) if path else None
        self.resolve_after = max(1, int(resolve_after))
        self.max_open = max(1, int(max_open))
        self.open: dict[str, Conflict] = {}
        self.closed: list[dict[str, Any]] = []
        self.last_tick = -1
        self.events = 0
        self.dropped = 0
        #: The tick journal owns the commit when the loop supplies one.
        self.autosave = True

    # ---------------------------------------------------------------- update
    def observe(self, verdict: Verdict, tick: int) -> Conflict | None:
        """Apply one verdict. A duplicate tick changes nothing."""
        tick = int(tick)
        if tick <= self.last_tick:
            return None
        self.last_tick = tick
        claim = str(getattr(verdict, "claim", "") or "").strip()
        if not claim:
            return None
        status = getattr(verdict, "status", None)
        self.events += 1

        if status is ClaimStatus.CONFLICTED:
            conflict = self.open.get(claim)
            if conflict is None:
                if len(self.open) >= self.max_open:
                    self.dropped += 1
                    return None
                conflict = Conflict(
                    claim=claim,
                    opened_tick=tick,
                    last_tick=tick,
                    forward=bool(verdict.forward),
                    reverse=bool(verdict.reverse),
                )
                self.open[claim] = conflict
            else:
                conflict.count += 1
                conflict.last_tick = tick
                conflict.forward = bool(verdict.forward)
                conflict.reverse = bool(verdict.reverse)
                conflict.agreements = 0
            if self.autosave:
                self.save()
            return conflict

        if status is ClaimStatus.VERIFIED and claim in self.open:
            conflict = self.open[claim]
            conflict.agreements += 1
            conflict.last_tick = tick
            if conflict.agreements >= self.resolve_after:
                conflict.closed_tick = tick
                del self.open[claim]
                self.closed.append(conflict.to_dict())
                if len(self.closed) > 200:
                    self.closed = self.closed[-200:]
                if self.autosave:
                    self.save()
                return conflict
            if self.autosave:
                self.save()
            return conflict
        return None

    # --------------------------------------------------------------- reads
    def is_open(self, claim: str) -> bool:
        return str(claim) in self.open

    def claims(self) -> set[str]:
        return set(self.open)

    def open_conflicts(self) -> list[Conflict]:
        return [self.open[claim] for claim in sorted(self.open)]

    def snapshot(self) -> dict[str, Any]:
        return {
            "open": len(self.open),
            "closed": len(self.closed),
            "claims": sorted(self.open),
            "last": ([conflict.to_dict() for conflict in self.open_conflicts()][-1]
                     if self.open else None),
            "last_closed": self.closed[-1] if self.closed else None,
            "last_tick": self.last_tick,
            "events": self.events,
            "dropped": self.dropped,
            "resolve_after": self.resolve_after,
        }

    def __len__(self) -> int:
        return len(self.open)

    # ------------------------------------------------------------ persistence
    def to_dict(self) -> dict[str, Any]:
        return {
            "version": FORMAT_VERSION,
            "resolve_after": self.resolve_after,
            "max_open": self.max_open,
            "last_tick": self.last_tick,
            "events": self.events,
            "dropped": self.dropped,
            "open": [self.open[claim].to_dict() for claim in sorted(self.open)],
            "closed": self.closed[-50:],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *,
                  path: str | Path | None = None) -> "ContradictionLog":
        if int(data.get("version", 0)) != FORMAT_VERSION:
            raise ValueError(f"unsupported contradiction format {data.get('version')!r}")
        log = cls(
            path=path,
            resolve_after=int(data.get("resolve_after", DEFAULT_RESOLVE_AFTER)),
            max_open=int(data.get("max_open", DEFAULT_MAX_OPEN)),
        )
        log.last_tick = int(data.get("last_tick", -1))
        log.events = int(data.get("events", 0))
        log.dropped = int(data.get("dropped", 0))
        for raw in data.get("open", ()):
            conflict = Conflict.from_dict(raw)
            if conflict.open:
                log.open[conflict.claim] = conflict
        log.closed = list(data.get("closed", []))[-200:]
        return log

    def save(self, path: str | Path | None = None) -> Path | None:
        target = Path(path) if path else self.path
        if target is None:
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), indent=1, sort_keys=True, ensure_ascii=False)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(payload, encoding="utf-8")
        os.replace(temporary, target)
        return target

    @classmethod
    def open_log(cls, home: str | Path | None = None, **kwargs: Any) -> "ContradictionLog":
        if home is None:
            return cls(**kwargs)
        path = Path(home) / SAVE_NAME
        if not path.is_file():
            return cls(path=path, **kwargs)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data, path=path)


def conflicting(verdicts: Iterable[Verdict], tick: int) -> list[Conflict]:
    """Convenience for tests: apply a sequence to one fresh log."""
    log = ContradictionLog()
    seen = []
    for verdict in verdicts:
        result = log.observe(verdict, tick)
        if result is not None:
            seen.append(result)
        tick += 1
    return seen
