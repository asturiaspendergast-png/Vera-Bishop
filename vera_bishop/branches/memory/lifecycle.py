"""Memory — the lifecycle of a memory.

The codex stores experience. This module gives a memory an *age*.

A record is written verbatim, then decays through four levels:

    verbatim  the sentence as it happened
    gist     the content words, in order, with the connective tissue gone
    trace    a handful of keywords, ranked, with the syntax gone
    residue  a name and a tick — the floor, which always remains

Compression is destructive and irreversible, on purpose. If the verbatim text
were kept alongside the gist there would be no decay at all, only an index; the
whole point is that she carries less forward than she experienced. Every level
keeps strictly fewer bytes than the one before, and the residue still names the
event, so nothing is ever fully gone.

What is *not* stored is the original. ``fidelity()`` compares a recall against a
text the caller still holds — it cannot be computed by the store, because by the
time a memory is a gist the original is not there to compare with. That
asymmetry is the model, not an omission.

Rehearsal is the counter-force. ``recall()`` reinforces: it moves the decay
anchor to now and adds resistance, so the same elapsed ticks cost a rehearsed
memory less than an unrehearsed one (the spacing effect). ``force_recall()`` is
different and deliberately disappointing: it reconstructs the best sentence the
stored material still permits, charges effort for it, and gets worse each time
it is asked, because the detail it is reaching for was dropped by compression
and cannot be manufactured back.

There is no wall clock in this file. Time is the tick count the caller supplies,
which is what makes a run replayable and a test exact.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

LEVEL_NAMES: tuple[str, ...] = ("verbatim", "gist", "trace", "residue")
VERBATIM, GIST, TRACE, RESIDUE = 0, 1, 2, 3

#: Effective (resistance-adjusted) age at which each level begins.
DEFAULT_THRESHOLDS: tuple[float, ...] = (0.0, 30.0, 75.0, 140.0)

#: Words that carry grammar rather than event. Removing these is what makes a
#: gist a gist; the noun and the verb stay.
STOPWORDS = frozenset({
    "the", "a", "an", "and", "or", "but", "if", "then", "than", "that", "this",
    "these", "those", "of", "to", "in", "on", "at", "for", "with", "from", "by",
    "as", "is", "are", "was", "were", "be", "been", "being", "it", "its", "i",
    "she", "he", "they", "we", "you", "my", "her", "his", "their", "our", "your",
    "there", "here", "not", "no", "so", "up", "down", "out", "into", "over",
})

TOKEN = re.compile(r"[A-Za-z0-9']+")
SAVE_NAME = "memory_lifecycle.json"
FORMAT_VERSION = 1


def tokens(text: str) -> list[str]:
    """Words, casefolded. Punctuation is not a token and never becomes one."""
    return [match.group(0).casefold() for match in TOKEN.finditer(text or "")]


def _char_grams(text: str, size: int = 3) -> Counter:
    joined = " ".join(tokens(text))
    if len(joined) < size:
        return Counter([joined]) if joined else Counter()
    return Counter(joined[i:i + size] for i in range(len(joined) - size + 1))


def fidelity(original: str, recalled: str) -> float:
    """How much of the original survives in the recall, in 0..1.

    Two measures, because one is not enough. Token F1 catches lost words and
    invented ones; character trigrams catch lost *shape* — a trace has the same
    words as a gist but not the same order or punctuation, and a metric that
    only counted tokens would call them equally faithful.

    Only exact identity scores 1.0.
    """
    if (original or "") == (recalled or ""):
        return 1.0
    a, b = Counter(tokens(original)), Counter(tokens(recalled))
    if not a or not b:
        return 0.0
    overlap = sum((a & b).values())
    token_score = 0.0
    if overlap:
        precision = overlap / sum(b.values())
        recall = overlap / sum(a.values())
        token_score = 2 * precision * recall / (precision + recall)
    grams_a, grams_b = _char_grams(original), _char_grams(recalled)
    gram_total = sum(grams_a.values()) + sum(grams_b.values())
    gram_score = 0.0
    if gram_total:
        gram_score = 2 * sum((grams_a & grams_b).values()) / gram_total
    return round(0.6 * token_score + 0.4 * gram_score, 6)


def _fit(candidate: str, current: str, minimum: int) -> str:
    """A level strictly smaller than the one before, and no smaller than minimum.

    The minimum exists because of the floor: a trace of one word cannot hold a
    residue that still names its subject. So a level is padded from the text it
    is compressing until it clears the floor, then trimmed below the level above
    it. Shrinkage is never traded for namelessness.
    """
    current_bytes = len(current.encode("utf-8"))
    words = candidate.split() or current.split()[:1]
    present = {word.casefold() for word in words}
    for word in current.split():
        if len(" ".join(words).encode("utf-8")) >= minimum:
            break
        if TOKEN.search(word) and word.casefold() not in present:
            words.append(word)
            present.add(word.casefold())
    while words and len(" ".join(words).encode("utf-8")) >= current_bytes:
        words.pop()
    while words and not TOKEN.search(words[-1]):
        # A trailing dash is punctuation, not a memory.
        words.pop()
    result = " ".join(words).strip()
    if result and len(result.encode("utf-8")) < current_bytes:
        return result
    # Infeasible only for a text barely longer than its own name: take a prefix.
    return current.encode("utf-8")[: max(1, current_bytes - 1)].decode("utf-8", "ignore").strip()


def to_gist(text: str, minimum: int = 1) -> str:
    """Content words in order; grammar dropped, sequence kept.

    A word with a number in it is content even when it carries punctuation:
    ``(3.1, 2.0)`` is where the event happened, and a gist that drops it has
    lost the place rather than the grammar.
    """
    kept = [word for word in text.split()
            if TOKEN.search(word) and word.casefold().strip("(),.;:!?\"'") not in STOPWORDS]
    if not kept:
        kept = [word for word in text.split() if TOKEN.search(word)]
    return _fit(" ".join(kept[:12]), text, minimum)


def to_trace(text: str, minimum: int = 1) -> str:
    """Keywords by weight: length first, then first appearance. No order left."""
    seen: dict[str, int] = {}
    for position, word in enumerate(tokens(text)):
        if word in STOPWORDS or word in seen:
            continue
        seen[word] = position
    ranked = sorted(seen.items(), key=lambda pair: (-len(pair[0]), pair[1]))[:5]
    return _fit(" ".join(word for word, _ in ranked), text, minimum)


def residue_text(subject: str, written_tick: int) -> str:
    """The floor: a name and a tick. Always present, always names the event."""
    name = subject.strip() or "event"
    return f"{name}|t{written_tick}"


@dataclass
class LifeRecord:
    """One experience, with its age and how much of it is left."""

    record_id: str
    kind: str
    subject: str
    verb: str
    text: str
    salience: float
    written_tick: int
    last_recalled: int | None = None
    rehearsals: int = 0
    level: int = VERBATIM
    force_count: int = 0
    effort_spent: float = 0.0

    @property
    def level_name(self) -> str:
        return LEVEL_NAMES[self.level]

    @property
    def nbytes(self) -> int:
        return len(self.text.encode("utf-8"))

    @property
    def anchor(self) -> int:
        """The tick decay is measured from: last rehearsal, or birth."""
        return self.written_tick if self.last_recalled is None else self.last_recalled

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "kind": self.kind,
            "subject": self.subject,
            "verb": self.verb,
            "text": self.text,
            "salience": round(self.salience, 4),
            "written_tick": self.written_tick,
            "last_recalled": self.last_recalled,
            "rehearsals": self.rehearsals,
            "level": self.level,
            "force_count": self.force_count,
            "effort_spent": round(self.effort_spent, 3),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "LifeRecord":
        return cls(
            record_id=str(data["record_id"]),
            kind=str(data.get("kind", "episodic")),
            subject=str(data.get("subject", "")),
            verb=str(data.get("verb", "")),
            text=str(data["text"]),
            salience=float(data.get("salience", 0.5)),
            written_tick=int(data["written_tick"]),
            last_recalled=None if data.get("last_recalled") is None else int(data["last_recalled"]),
            rehearsals=int(data.get("rehearsals", 0)),
            level=int(data.get("level", 0)),
            force_count=int(data.get("force_count", 0)),
            effort_spent=float(data.get("effort_spent", 0.0)),
        )


@dataclass
class Recall:
    """What came back, and what it cost to get it."""

    record_id: str
    content: str
    level: int
    reconstructed: bool = False
    cost: float = 0.0
    effort_left: float = 0.0
    reason: str = ""

    @property
    def level_name(self) -> str:
        return LEVEL_NAMES[self.level]

    @property
    def nbytes(self) -> int:
        return len(self.content.encode("utf-8"))

    @property
    def ok(self) -> bool:
        return not self.reason or self.reconstructed

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "content": self.content,
            "level": self.level_name,
            "reconstructed": self.reconstructed,
            "cost": round(self.cost, 3),
            "effort_left": round(self.effort_left, 3),
            "reason": self.reason,
        }


class MemoryLifecycle:
    """Every experience she has had, at whatever is left of it."""

    def __init__(
        self,
        *,
        seed: int = 0x5EED,
        path: str | Path | None = None,
        thresholds: Iterable[float] | None = None,
        effort_cap: float = 10.0,
        effort_per_tick: float = 1.0,
        initial_effort: float = 4.0,
    ) -> None:
        self.seed = int(seed)
        self.path = Path(path) if path else None
        self.thresholds = tuple(thresholds) if thresholds else DEFAULT_THRESHOLDS
        if len(self.thresholds) != len(LEVEL_NAMES):
            raise ValueError("there must be exactly one threshold per level")
        self.effort_cap = float(effort_cap)
        self.effort_per_tick = float(effort_per_tick)
        self.effort = float(initial_effort)
        self.records: dict[str, LifeRecord] = {}
        self.tick = 0
        self._written = 0

    # ---------------------------------------------------------------- writes
    def write(
        self,
        *,
        kind: str,
        subject: str,
        verb: str,
        detail: str = "",
        salience: float = 0.5,
        tick: int | None = None,
    ) -> LifeRecord:
        """Record an experience verbatim. Nothing is summarised at birth."""
        tick = self.tick if tick is None else int(tick)
        subject = str(subject).strip() or "something"
        verb = str(verb).strip() or "noticed"
        detail = str(detail).strip()
        text = f"{verb} {subject}" + (f" — {detail}" if detail else "")
        self._written += 1
        digest = hashlib.sha256(
            f"{self.seed}|{tick}|{kind}|{text}|{self._written}".encode("utf-8")
        ).hexdigest()
        record = LifeRecord(
            record_id=digest[:12],
            kind=str(kind),
            subject=subject,
            verb=verb,
            text=text,
            salience=max(0.0, min(1.0, float(salience))),
            written_tick=tick,
        )
        self.records[record.record_id] = record
        return record

    # ------------------------------------------------------------------ time
    def resistance(self, record: LifeRecord) -> float:
        """How much the passage of time is slowed: salience and rehearsal.

        A salient memory resists decay; so does one she has recalled. The
        coefficient on rehearsals is what produces the spacing effect: two
        recalls do not merely reset the clock, they make the next interval
        cheaper than the first.
        """
        return 1.0 + 0.8 * record.salience + 0.45 * record.rehearsals

    def effective_age(self, record: LifeRecord, tick: int | None = None) -> float:
        tick = self.tick if tick is None else int(tick)
        elapsed = max(0, tick - record.anchor)
        return elapsed / self.resistance(record)

    def level_for(self, record: LifeRecord, tick: int | None = None) -> int:
        age = self.effective_age(record, tick)
        level = VERBATIM
        for index, threshold in enumerate(self.thresholds):
            if age >= threshold:
                level = index
        return level

    def _compress_due(self) -> list[LifeRecord]:
        """Compress everything that has aged past its next threshold."""
        changed: list[LifeRecord] = []
        for record in self.records.values():
            target = self.level_for(record)
            while record.level < target and self.compress(record.record_id):
                changed.append(record)
        return changed

    def pass_tick(self, tick: int | None = None) -> list[LifeRecord]:
        """One tick of the caller's clock, never a clock of this module's own.

        The loop owns time. It hands the store the tick number it just ran, the
        store regenerates a little retrieval effort and compresses whatever has
        aged. The clock never moves backwards, so a restored memory cannot be
        made younger by restarting the process at tick 1.
        """
        self.tick = max(self.tick, self.tick + 1 if tick is None else int(tick))
        self.effort = min(self.effort_cap, self.effort + self.effort_per_tick)
        return self._compress_due()

    def advance(self, ticks: int = 1) -> list[LifeRecord]:
        """Let time pass on the store's own clock (for tests and demos)."""
        changed: list[LifeRecord] = []
        for _ in range(max(0, int(ticks))):
            changed.extend(self.pass_tick())
        return changed

    def compress(self, record_id: str) -> bool:
        """Drop one level. Returns False at the floor, which is never removed."""
        record = self.records.get(record_id)
        if record is None or record.level >= RESIDUE:
            return False
        floor = residue_text(record.subject, record.written_tick)
        floor_bytes = len(floor.encode("utf-8"))
        if record.level == VERBATIM:
            compressed = to_gist(record.text, minimum=floor_bytes + 2)
        elif record.level == GIST:
            compressed = to_trace(record.text, minimum=floor_bytes + 1)
        else:
            compressed = floor
        if record.level == RESIDUE - 1:
            # The last step lands on the floor itself.
            compressed = floor if len(floor.encode("utf-8")) < record.nbytes else compressed
        if len(compressed.encode("utf-8")) >= record.nbytes:
            compressed = _fit(compressed, record.text, minimum=1)
        if not compressed:
            # A name is one token; even an empty text keeps its first letter.
            compressed = tokens(record.subject)[0][:1] if tokens(record.subject) else "·"
        record.text = compressed
        record.level += 1
        return True

    # ---------------------------------------------------------------- recall
    def recall(self, record_id: str, *, tick: int | None = None) -> Recall | None:
        """Read a memory back at its current level. Reading is rehearsal."""
        record = self.records.get(record_id)
        if record is None:
            return None
        tick = self.tick if tick is None else int(tick)
        record.last_recalled = tick
        record.rehearsals += 1
        return Recall(record_id=record.record_id, content=record.text,
                      level=record.level, effort_left=self.effort)

    def force_recall(self, record_id: str, *, tick: int | None = None) -> Recall:
        """Effortful reconstruction: better than the residue, never the original.

        The cost rises with each attempt and the result gets thinner, because
        the words it is reaching for were discarded by compression. There is no
        loop back to perfect fidelity from here.
        """
        record = self.records.get(record_id)
        if record is None:
            return Recall("", "", VERBATIM, reason="no such memory")
        cost = 2.0 + record.force_count
        if self.effort + 1e-9 < cost:
            return Recall(record.record_id, record.text, record.level,
                          reason=f"needs {cost:.0f} effort, has {self.effort:.0f}",
                          cost=cost, effort_left=self.effort)
        if record.level == VERBATIM:
            # Nothing has been lost yet, so there is nothing to reconstruct.
            self.effort = max(0.0, self.effort - cost)
            record.force_count += 1
            record.effort_spent += cost
            return Recall(record.record_id, record.text, record.level,
                          cost=cost, effort_left=self.effort)
        self.effort = max(0.0, self.effort - cost)
        record.force_count += 1
        record.effort_spent += cost
        # Each attempt recovers less than the one before: the first still names
        # the tick, the second only what happened, the third only what it was
        # about. That is the whole shape of effortful memory — the effort keeps
        # rising and the return keeps falling. There is no fourth clause to
        # find, because those tokens are not stored anywhere.
        attempt = record.force_count
        if attempt == 1:
            content = f"{record.verb} {record.subject} — tick {record.written_tick} [r{attempt}]"
        elif attempt == 2:
            content = f"{record.verb} {record.subject} [r{attempt}]"
        else:
            content = f"{record.subject} [r{attempt}]"
        # One level better than what is stored, but never a claim of verbatim:
        # that is gone. Nothing is written back, because the bytes were never
        # kept — the improvement exists only in this return value.
        level = max(GIST, record.level - 1)
        return Recall(record_id=record.record_id, content=content, level=level,
                      reconstructed=True, cost=cost, effort_left=self.effort)

    # ---------------------------------------------------------------- topics
    def topic(self, present: Iterable[str] = ()) -> LifeRecord | None:
        """The most-decayed record, optionally only among subjects she can see.

        Deterministic: sorted by effective age, then by record id. Used by the
        loop to rehearse what is in front of her and by the voice to speak from
        what is left rather than from what is whole.
        """
        seen = {str(label) for label in present}
        candidates = [record for record in self.records.values()
                      if (not seen or record.subject in seen)]
        if not candidates:
            return None
        return min(candidates, key=lambda r: (-self.effective_age(r), r.record_id))

    def oldest_degraded(self) -> LifeRecord | None:
        degraded = [record for record in self.records.values() if record.level > VERBATIM]
        if not degraded:
            return None
        return min(degraded, key=lambda r: (-self.effective_age(r), r.record_id))

    def get(self, record_id: str) -> LifeRecord | None:
        return self.records.get(record_id)

    def by_subject(self, subject: str) -> list[LifeRecord]:
        return [record for record in self.records.values() if record.subject == subject]

    def __len__(self) -> int:
        return len(self.records)

    # -------------------------------------------------------------- telemetry
    def counts(self) -> dict[str, int]:
        out = {name: 0 for name in LEVEL_NAMES}
        for record in self.records.values():
            out[record.level_name] += 1
        return out

    def stats(self) -> dict[str, Any]:
        return {
            "records": len(self.records),
            "levels": self.counts(),
            "bytes": sum(record.nbytes for record in self.records.values()),
            "tick": self.tick,
            "effort": round(self.effort, 3),
            "rehearsed": sum(1 for record in self.records.values() if record.rehearsals),
            "forced": sum(record.force_count for record in self.records.values()),
            "seed": self.seed,
        }

    # ------------------------------------------------------------ persistence
    def to_dict(self) -> dict[str, Any]:
        return {
            "version": FORMAT_VERSION,
            "seed": self.seed,
            "tick": self.tick,
            "effort": round(self.effort, 6),
            "written": self._written,
            "thresholds": list(self.thresholds),
            "records": [record.to_dict() for record in self.records.values()],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, path: str | Path | None = None) -> "MemoryLifecycle":
        if int(data.get("version", 0)) != FORMAT_VERSION:
            raise ValueError(f"unsupported lifecycle format {data.get('version')!r}")
        store = cls(
            seed=int(data.get("seed", 0x5EED)),
            path=path,
            thresholds=data.get("thresholds"),
            initial_effort=float(data.get("effort", 4.0)),
        )
        store.tick = int(data.get("tick", 0))
        store.effort = float(data.get("effort", 4.0))
        store._written = int(data.get("written", 0))
        for raw in data.get("records", []):
            record = LifeRecord.from_dict(raw)
            store.records[record.record_id] = record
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
    def open(cls, home: str | Path | None = None, **kwargs: Any) -> "MemoryLifecycle":
        """Load from ``home`` if it holds a lifecycle, otherwise start empty."""
        if home is None:
            return cls(**kwargs)
        path = Path(home) / SAVE_NAME
        if not path.is_file():
            return cls(path=path, **kwargs)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data, path=path)
