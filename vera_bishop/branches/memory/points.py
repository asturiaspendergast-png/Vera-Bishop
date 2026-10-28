"""Memory — the point ledger: where a thing was, and whether to believe it.

A memory of *where* is different from a memory of *what*. The Codex can say
``you saw the cat at (3.1, 2.0)``; recollection can hand her that point as a
cue. Neither can say whether the point is still true. This ledger can, and it
is deliberately blunt about it:

* every point she observes gets a **flag tag**: ``known:true`` (it was there
  when she last looked) or ``known:false`` (she went back and it was gone);
* **trust is exactly** ``known:true``. A false point is never trusted, and a
  point that has no record is not trusted either — an unknown place is not a
  place she may walk to on the strength of a guess;
* when a point was ``known:true`` and is later found empty, the flag flips to
  ``known:false`` and an **objection** is recorded. The executive can say it
  out loud (``speak`` with target ``deception``); the sentence is the
  observable part of no longer believing the point.

The tags are the state, not decoration: ``deceived`` marks a point that was
true and later lied, and ``reverified`` marks one that came back. A subject she
sees again at a new point is trusted again at the new point; the old point is
not retroactively made true.

This is not a belief system and it does not model intent. "Deception" here is
the plain observation that a trusted point stopped holding; nothing in this
module decides whether a person, a cat or the room is responsible. The word is
kept because the behaviour the owner asked for is the objection, not a theory
of mind.

The clock is the tick. No wall time, no threads: two ledgers fed the same
observations are identical, and the file is written with the same atomic rename
as the other learned stores.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable, Mapping

SAVE_NAME = "points.json"
FORMAT_VERSION = 1

KNOWN_TRUE = "known:true"
KNOWN_FALSE = "known:false"
DECEIVED = "deceived"
REVERIFIED = "reverified"

#: How close she must stand to the remembered point for its absence to mean
#: anything. This is "underfoot", not "somewhere in the same room": a thing
#: out of sight from across the room is not evidence of a lie.
CHECK_RADIUS = 0.75

#: The ledger is bounded. Points are evicted by last contact, oldest first.
MAX_POINTS = 128

#: Objections are bounded too: a mind that can queue every disappointment is a
#: grudge, not a memory.
MAX_OBJECTIONS = 8


def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return ((float(a[0]) - float(b[0])) ** 2 + (float(a[1]) - float(b[1])) ** 2) ** 0.5


def _bare(label: str) -> str:
    """``sight:cat`` and ``cat`` name the same subject."""
    return str(label).split(":", 1)[-1].strip()


@dataclass
class KnownPoint:
    """One subject, one point, and the flag she last set on it."""

    subject: str
    x: float
    y: float
    tick: int
    flag: str = "true"
    last_true_tick: int = 0
    sightings: int = 1
    falsifications: int = 0
    tags: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.subject = _bare(self.subject)
        if not self.subject:
            raise ValueError("a point must name a subject")
        self.x = float(self.x)
        self.y = float(self.y)
        self.tick = int(self.tick)
        self.flag = "true" if str(self.flag).lower() == "true" else "false"
        self.last_true_tick = int(self.last_true_tick or (self.tick if self.flag == "true" else 0))
        self.sightings = max(1, int(self.sightings))
        self.falsifications = max(0, int(self.falsifications))
        self.retag()

    def retag(self) -> None:
        """Derive the tag list from the flag. The flag is the single truth."""
        tags = [KNOWN_TRUE if self.trusted else KNOWN_FALSE]
        if self.falsifications:
            tags.append(DECEIVED)
        if self.falsifications and self.trusted:
            tags.append(REVERIFIED)
        self.tags = tags

    @property
    def trusted(self) -> bool:
        """Trust is the last known point being true, and nothing else."""
        return self.flag == "true"

    @property
    def point(self) -> tuple[float, float]:
        return (self.x, self.y)

    def to_dict(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "x": round(self.x, 6),
            "y": round(self.y, 6),
            "tick": self.tick,
            "flag": self.flag,
            "last_true_tick": self.last_true_tick,
            "sightings": self.sightings,
            "falsifications": self.falsifications,
            # Persisted as well as derived, so a reader never has to trust a
            # serialiser to recompute the flags the same way.
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "KnownPoint":
        point = cls(
            subject=str(data["subject"]),
            x=float(data.get("x", 0.0)),
            y=float(data.get("y", 0.0)),
            tick=int(data.get("tick", 0)),
            flag=str(data.get("flag", "true")),
            last_true_tick=int(data.get("last_true_tick", 0)),
            sightings=int(data.get("sightings", 1)),
            falsifications=int(data.get("falsifications", 0)),
        )
        stored = [str(tag) for tag in data.get("tags", ())]
        if stored and sorted(stored) != sorted(point.tags):
            # The tags are derived; a disagreement is a file edited by hand.
            # Keep the derived list rather than serving two truths.
            point.tags = point.tags
        return point


@dataclass(frozen=True)
class Objection:
    """A trusted point that was found empty, and whether she has said so."""

    subject: str
    x: float
    y: float
    was_tick: int
    found_tick: int
    spoken_tick: int = 0

    @property
    def spoken(self) -> bool:
        return self.spoken_tick > 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "x": round(float(self.x), 6),
            "y": round(float(self.y), 6),
            "was_tick": int(self.was_tick),
            "found_tick": int(self.found_tick),
            "spoken_tick": int(self.spoken_tick),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Objection":
        return cls(
            subject=_bare(str(data["subject"])),
            x=float(data.get("x", 0.0)),
            y=float(data.get("y", 0.0)),
            was_tick=int(data.get("was_tick", 0)),
            found_tick=int(data.get("found_tick", 0)),
            spoken_tick=int(data.get("spoken_tick", 0)),
        )


class PointLedger:
    """Where things were, flagged true or false, on the tick clock."""

    def __init__(self, *, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else None
        self.points: dict[str, KnownPoint] = {}
        self.objections: list[Objection] = []

    # ------------------------------------------------------------ observation
    def get(self, subject: str) -> KnownPoint | None:
        return self.points.get(_bare(subject))

    def observe(self, subject: str, point: tuple[float, float], tick: int) -> KnownPoint:
        """Record that ``subject`` was at ``point`` now.

        Seeing it again is a verification, and it is trusted from this tick on.
        It does not rewrite history: the previous falsification count stays, so
        the tags still show that the point lied once.
        """
        name = _bare(subject)
        if not name:
            raise ValueError("a point must name a subject")
        now = int(tick)
        existing = self.points.get(name)
        if existing is None:
            entry = KnownPoint(subject=name, x=point[0], y=point[1], tick=now,
                               flag="true", last_true_tick=now)
            self.points[name] = entry
            self._enforce_capacity()
            return entry
        existing.x = float(point[0])
        existing.y = float(point[1])
        existing.tick = now
        existing.flag = "true"
        existing.last_true_tick = now
        existing.sightings += 1
        existing.retag()
        return existing

    def observe_percepts(self, percepts: Iterable[Any], tick: int) -> list[KnownPoint]:
        """Record every percept that carries a point. Non-spatial senses are skipped."""
        out: list[KnownPoint] = []
        for percept in percepts:
            spatial = getattr(percept, "spatial", None)
            label = getattr(percept, "label", "")
            if spatial is None or not label:
                continue
            out.append(self.observe(label, spatial, tick))
        return out

    def falsify(self, subject: str, tick: int) -> Objection | None:
        """The point was true and is not. Flip it, and owe an objection."""
        entry = self.points.get(_bare(subject))
        if entry is None or not entry.trusted:
            return None
        now = int(tick)
        entry.flag = "false"
        entry.tick = now
        entry.falsifications += 1
        entry.retag()
        objection = Objection(
            subject=entry.subject, x=entry.x, y=entry.y,
            was_tick=entry.last_true_tick, found_tick=now,
        )
        self.objections.append(objection)
        if len(self.objections) > MAX_OBJECTIONS:
            self.objections = self.objections[-MAX_OBJECTIONS:]
        return objection

    def check(
        self,
        position: tuple[float, float],
        present: Iterable[str],
        tick: int,
        *,
        radius: float = CHECK_RADIUS,
    ) -> list[Objection]:
        """Falsify every trusted point she is standing on and cannot perceive.

        Only points within ``radius`` are judged: absence from across the room
        says nothing about a point she has not reached.
        """
        here = {_bare(label) for label in present}
        out: list[Objection] = []
        for name in sorted(self.points):
            entry = self.points[name]
            if not entry.trusted or name in here:
                continue
            if _distance(position, entry.point) > radius:
                continue
            objection = self.falsify(name, tick)
            if objection is not None:
                out.append(objection)
        return out

    # ---------------------------------------------------------------- reading
    def trusted(self) -> dict[str, tuple[float, float]]:
        """Exactly the points whose last known flag is true."""
        return {name: entry.point
                for name, entry in sorted(self.points.items())
                if entry.trusted}

    def distrusted(self) -> dict[str, tuple[float, float]]:
        """Points that lied, or were never verified. Included for telemetry."""
        return {name: entry.point
                for name, entry in sorted(self.points.items())
                if not entry.trusted}

    def is_trusted(self, subject: str) -> bool:
        entry = self.get(subject)
        return bool(entry and entry.trusted)

    def pending_objection(self) -> Objection | None:
        """The oldest objection she has not said out loud yet, if any."""
        for objection in self.objections:
            if not objection.spoken:
                return objection
        return None

    def acknowledge(self, tick: int, objection: Objection | None = None) -> bool:
        """Mark the pending objection (or the one given) as spoken."""
        target = objection or self.pending_objection()
        if target is None:
            return False
        for index, candidate in enumerate(self.objections):
            if (candidate.subject == target.subject
                    and candidate.found_tick == target.found_tick
                    and not candidate.spoken):
                self.objections[index] = replace(candidate, spoken_tick=int(tick))
                return True
        return False

    def _enforce_capacity(self) -> None:
        while len(self.points) > MAX_POINTS:
            oldest = min(self.points.values(), key=lambda entry: (entry.tick, entry.subject))
            del self.points[oldest.subject]

    # ------------------------------------------------------- inspection / io
    def snapshot(self) -> dict[str, Any]:
        return {
            "points": len(self.points),
            "trusted": sorted(self.trusted()),
            "distrusted": sorted(self.distrusted()),
            "objections": len(self.objections),
            "pending": (self.pending_objection().to_dict()
                        if self.pending_objection() is not None else None),
            "tags": {name: list(entry.tags) for name, entry in sorted(self.points.items())},
            "store": str(self.path) if self.path else None,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": FORMAT_VERSION,
            "points": [entry.to_dict() for _, entry in sorted(self.points.items())],
            "objections": [objection.to_dict() for objection in self.objections],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *,
                  path: str | Path | None = None) -> "PointLedger":
        if int(data.get("version", 0)) != FORMAT_VERSION:
            raise ValueError(f"unsupported points format {data.get('version')!r}")
        ledger = cls(path=path)
        for raw in data.get("points", []):
            entry = KnownPoint.from_dict(raw)
            ledger.points[entry.subject] = entry
        ledger.objections = [Objection.from_dict(raw) for raw in data.get("objections", [])]
        ledger._enforce_capacity()
        return ledger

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
    def open(cls, home: str | Path | None = None) -> "PointLedger":
        """Load ``points.json`` if it is there; otherwise start empty."""
        if home is None:
            return cls()
        path = Path(home) / SAVE_NAME
        if not path.is_file():
            return cls(path=path)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data, path=path)
