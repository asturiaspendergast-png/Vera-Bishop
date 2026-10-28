"""Memory — consolidation: repetition becomes one claim.

The Codex keeps every experience verbatim and, by Law 4, never rewrites an
original. That is the right rule for evidence and the wrong shape for recall:
after two hundred ticks the log holds dozens of nearly identical ``saw lamp``
records, and asking it what the room is like returns the same sentence many
times. This module adds the missing *projection*: when a subject has been
experienced often enough, over enough time, one ``semantic`` record is written
that names the subject, the count, the window and the ids of the records it
stands for. The originals stay exactly where they were. Nothing is deleted, and
nothing is revised.

This is a rewrite, not a copy, of recovered module 103
(``archive_extract/vera_core_v1/core/learning/consolidation.py``). The gate is
the same shape the recovered engine used — support, replay/salience, a
minimum score, and a commit that only a downstream writer performs — but the
inputs here are :class:`~vera_bishop.branches.memory.lifecycle.LifeRecord`
objects with tick clocks, not wall-clock learning events. Keeping it native is
deliberate: the recovered engine's timestamps come from ``time.time()``, and a
memory that changes with the wall clock cannot be replayed.

The rules, stated so a test can invert each one:

* a summary exists only when the same subject appears at least
  ``minimum_support`` times, across at least ``minimum_span`` ticks, with a mean
  salience at or above ``minimum_salience``;
* the summary cites the record ids it was built from, so it is auditable;
* evidence is consumed once: running the same tick twice writes no second
  summary, and a restart does not repeat one;
* every summary is written as ``semantic`` / ``inferred`` — a repetition is not
  a direct observation of a new fact.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from .lifecycle import LifeRecord, MemoryLifecycle

SAVE_NAME = "consolidation.json"
FORMAT_VERSION = 1

#: How often the loop offers records to the consolidator. Twelve ticks is two
#: drifter cadences: long enough for a subject to recur, short enough that a
#: summary is not built from a whole session at once.
DEFAULT_CADENCE = 12

#: A subject must be seen this many times before it is more than an incident.
DEFAULT_MINIMUM_SUPPORT = 5

#: And across this many ticks, so five sightings in one crowded tick do not
#: qualify — that is one moment, not a pattern.
DEFAULT_MINIMUM_SPAN = 3

#: Mean salience floor. A subject she barely attended to is not worth a claim.
DEFAULT_MINIMUM_SALIENCE = 0.35

#: A summary cites at most this many evidence ids. The full list would make the
#: summary as long as the records it replaces; the ids are a handle, not a copy.
MAX_EVIDENCE = 8


@dataclass(frozen=True)
class Summary:
    """One consolidated claim, and the records it stands for."""

    subject: str
    support: int
    first_tick: int
    last_tick: int
    verbs: tuple[str, ...]
    evidence: tuple[str, ...]
    score: float
    content: str
    record_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "support": self.support,
            "first_tick": self.first_tick,
            "last_tick": self.last_tick,
            "verbs": list(self.verbs),
            "evidence": list(self.evidence),
            "score": self.score,
            "content": self.content,
            "record_id": self.record_id,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Summary":
        return cls(
            subject=str(data["subject"]),
            support=int(data["support"]),
            first_tick=int(data["first_tick"]),
            last_tick=int(data["last_tick"]),
            verbs=tuple(str(v) for v in data.get("verbs", ())),
            evidence=tuple(str(e) for e in data.get("evidence", ())),
            score=float(data.get("score", 0.0)),
            content=str(data.get("content", "")),
            record_id=str(data.get("record_id", "")),
        )


@dataclass
class ConsolidationReport:
    """What one pass examined, what it wrote, and what it left for later."""

    tick: int
    examined: int = 0
    groups: int = 0
    summaries: list[Summary] = field(default_factory=list)
    deferred: int = 0
    skipped: int = 0
    source_bytes: int = 0
    summary_bytes: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "tick": self.tick,
            "examined": self.examined,
            "groups": self.groups,
            "summaries": [summary.to_dict() for summary in self.summaries],
            "deferred": self.deferred,
            "skipped": self.skipped,
            "source_bytes": self.source_bytes,
            "summary_bytes": self.summary_bytes,
        }


class Consolidator:
    """Turn repeated life records into a small number of semantic records."""

    def __init__(
        self,
        memory: Any,
        *,
        path: str | Path | None = None,
        cadence: int = DEFAULT_CADENCE,
        minimum_support: int = DEFAULT_MINIMUM_SUPPORT,
        minimum_span: int = DEFAULT_MINIMUM_SPAN,
        minimum_salience: float = DEFAULT_MINIMUM_SALIENCE,
        minimum_score: float = 0.5,
        max_evidence: int = MAX_EVIDENCE,
    ) -> None:
        if minimum_support < 1:
            raise ValueError("minimum_support must be >= 1")
        if minimum_span < 1:
            raise ValueError("minimum_span must be >= 1")
        self.memory = memory
        self.path = Path(path) if path else None
        self.cadence = max(1, int(cadence))
        self.minimum_support = int(minimum_support)
        self.minimum_span = int(minimum_span)
        self.minimum_salience = float(minimum_salience)
        self.minimum_score = float(minimum_score)
        self.max_evidence = max(1, int(max_evidence))
        self.summaries: list[Summary] = []
        self._consumed: set[str] = set()
        self.last_tick = -1
        self.runs = 0

    # ---------------------------------------------------------------- cadence
    def due(self, tick: int) -> bool:
        """True once per cadence, and never twice for the same tick."""
        return tick > 0 and tick % self.cadence == 0 and tick > self.last_tick

    # ------------------------------------------------------------------ score
    def score(self, *, support: int, salience: float) -> float:
        """A bounded heuristic, not a probability.

        Support is capped at twice the floor so the tenth sighting is not worth
        twice the fifth; salience is the mean attention the subject received.
        The weights are stated here rather than hidden in a threshold.
        """
        support_score = min(1.0, support / (self.minimum_support * 2.0))
        return round(0.6 * support_score + 0.4 * max(0.0, min(1.0, salience)), 4)

    # -------------------------------------------------------------- one pass
    def run(self, lifecycle: MemoryLifecycle, tick: int | None = None,
            *, persist: bool = True) -> ConsolidationReport:
        """Examine records that have had time to repeat; write qualifying summaries.

        ``persist=False`` is for the tick journal: the loop stages this store's
        payload with every other store and writes the set in one commit, so a
        summary can never outlive the life records it cites.
        """
        tick = lifecycle.tick if tick is None else int(tick)
        report = ConsolidationReport(tick=tick)
        self.runs += 1
        self.last_tick = max(self.last_tick, tick)

        candidates: list[LifeRecord] = []
        for record in lifecycle.records.values():
            if record.record_id in self._consumed:
                report.skipped += 1
                continue
            # An event needs time to recur. Judging a subject on the tick it was
            # first seen would call every incident a pattern.
            if tick - record.written_tick < self.minimum_span:
                report.skipped += 1
                continue
            candidates.append(record)

        report.examined = len(candidates)
        groups: dict[str, list[LifeRecord]] = {}
        for record in candidates:
            groups.setdefault(record.subject, []).append(record)
        report.groups = len(groups)

        for subject in sorted(groups):
            group = groups[subject]
            support = len(group)
            first_tick = min(record.written_tick for record in group)
            last_tick = max(record.written_tick for record in group)
            span = last_tick - first_tick
            mean_salience = sum(record.salience for record in group) / support
            score = self.score(support=support, salience=mean_salience)
            if (support < self.minimum_support
                    or span < self.minimum_span
                    or mean_salience < self.minimum_salience
                    or score < self.minimum_score):
                report.deferred += 1
                continue

            evidence = tuple(record.record_id for record in group[: self.max_evidence])
            verbs = tuple(sorted({record.verb for record in group}))
            content = (
                f"repeatedly {'/'.join(verbs)}: {subject} — {support} times "
                f"between tick {first_tick} and tick {last_tick}"
            )
            report.source_bytes += sum(record.nbytes for record in group)
            report.summary_bytes += len(content.encode("utf-8"))
            record_id = self.memory.remember(
                content=content,
                kind="semantic",
                source="consolidation",
                confidence=min(0.9, 0.5 + 0.04 * support),
                # A repetition is inferred from evidence; it is not a new
                # observation, and the Codex vocabulary has a word for that.
                verification="inferred",
                tags=[
                    "semantic", "consolidated", f"subject:{subject}",
                    f"support:{support}", f"window:{first_tick}-{last_tick}",
                    *(f"evidence:{record_id}" for record_id in evidence),
                ],
            )
            summary = Summary(
                subject=subject, support=support, first_tick=first_tick,
                last_tick=last_tick, verbs=verbs, evidence=evidence,
                score=score, content=content, record_id=record_id,
            )
            self.summaries.append(summary)
            report.summaries.append(summary)
            for record in group:
                self._consumed.add(record.record_id)

        if report.summaries and persist:
            self.save()
        return report

    # ------------------------------------------------------------- inspection
    def stats(self) -> dict[str, Any]:
        return {
            "summaries": len(self.summaries),
            "consumed": len(self._consumed),
            "last_tick": self.last_tick,
            "cadence": self.cadence,
            "support_floor": self.minimum_support,
            "span_floor": self.minimum_span,
        }

    def recent(self, limit: int = 5) -> list[dict[str, Any]]:
        return [summary.to_dict() for summary in self.summaries[-max(0, limit):]]

    def __len__(self) -> int:
        return len(self.summaries)

    # ------------------------------------------------------------ persistence
    def to_dict(self) -> dict[str, Any]:
        return {
            "version": FORMAT_VERSION,
            "cadence": self.cadence,
            "minimum_support": self.minimum_support,
            "minimum_span": self.minimum_span,
            "minimum_salience": self.minimum_salience,
            "last_tick": self.last_tick,
            "runs": self.runs,
            "consumed": sorted(self._consumed),
            "summaries": [summary.to_dict() for summary in self.summaries],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], memory: Any, *,
                  path: str | Path | None = None) -> "Consolidator":
        if int(data.get("version", 0)) != FORMAT_VERSION:
            raise ValueError(f"unsupported consolidation format {data.get('version')!r}")
        store = cls(
            memory,
            path=path,
            cadence=int(data.get("cadence", DEFAULT_CADENCE)),
            minimum_support=int(data.get("minimum_support", DEFAULT_MINIMUM_SUPPORT)),
            minimum_span=int(data.get("minimum_span", DEFAULT_MINIMUM_SPAN)),
            minimum_salience=float(data.get("minimum_salience", DEFAULT_MINIMUM_SALIENCE)),
        )
        store.last_tick = int(data.get("last_tick", -1))
        store.runs = int(data.get("runs", 0))
        store._consumed = {str(record_id) for record_id in data.get("consumed", ())}
        store.summaries = [Summary.from_dict(raw) for raw in data.get("summaries", ())]
        return store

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
    def open(cls, home: str | Path | None, memory: Any) -> "Consolidator":
        """Load from ``home`` if it holds a consolidator, otherwise start empty."""
        if home is None:
            return cls(memory)
        path = Path(home) / SAVE_NAME
        if not path.is_file():
            return cls(memory, path=path)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data, memory, path=path)
