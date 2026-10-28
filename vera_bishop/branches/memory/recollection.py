"""Memory — recollection.

The codex stores experience. This module is the part that turns stored records
back into something a decision can act on, which is a different job from
storage and was, until now, missing: the loop recalled records every tick and
used only their *count*.

It reads tags, not prose. A record becomes a cue only when it carries the
structured tags ``codex_bridge`` writes (``label:`` and ``at:``). A record
without them — an action note, a conflict, a summary, anything written before
tagging existed — is skipped rather than guessed at from its text. That rule is
the whole reason this is a separate module: parsing content strings would make
every wording change a behaviour change.

What a cue is *not*: a belief. It is a remembered sighting with a point and a
count. Confidence comes from the number of independent sightings, and a cue can
only ever move her toward a place she actually observed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

LABEL_TAG = "label:"
AT_TAG = "at:"


def _tag(record: Mapping[str, Any], prefix: str) -> str | None:
    """First tag with this prefix, minus the prefix. None when absent."""
    for raw in record.get("tags") or ():
        text = str(raw)
        if text.startswith(prefix):
            value = text[len(prefix):].strip()
            if value:
                return value
    return None


def _point(value: str) -> tuple[float, float] | None:
    """Parse ``x,y`` into a point. Anything malformed is no point at all."""
    parts = value.split(",")
    if len(parts) != 2:
        return None
    try:
        return (float(parts[0]), float(parts[1]))
    except ValueError:
        return None


@dataclass(frozen=True)
class MemoryCue:
    """One subject she remembers having seen somewhere."""

    subject: str
    point: tuple[float, float]
    sightings: int = 1
    last_seen: str = ""
    memory_ids: tuple[str, ...] = ()
    sample: str = ""

    @property
    def confidence(self) -> float:
        """More sightings, more trust — bounded well below certainty.

        Three sightings give 0.5, ten give 0.74, and the cap is 0.8. A sighting
        count is evidence of frequency, not of correctness; the ceiling keeps
        a familiar object from being treated as verified.
        """
        return min(0.8, 0.2 + 0.06 * self.sightings)

    def to_dict(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "x": round(self.point[0], 3),
            "y": round(self.point[1], 3),
            "sightings": self.sightings,
            "confidence": round(self.confidence, 3),
            "last_seen": self.last_seen,
        }


@dataclass
class Recollection:
    """The cues recovered from one recall, keyed by subject."""

    cues: dict[str, MemoryCue] = field(default_factory=dict)
    skipped: int = 0

    @classmethod
    def from_hits(cls, hits: Iterable[Mapping[str, Any]]) -> "Recollection":
        """Build cues from recalled records; untagged records are counted, not read."""
        merged: dict[str, MemoryCue] = {}
        skipped = 0
        for record in hits or ():
            subject = _tag(record, LABEL_TAG)
            raw_point = _tag(record, AT_TAG)
            point = _point(raw_point) if raw_point else None
            if not subject or point is None:
                skipped += 1
                continue
            seen_at = str(record.get("created_at") or "")
            previous = merged.get(subject)
            if previous is None:
                merged[subject] = MemoryCue(
                    subject=subject,
                    point=point,
                    sightings=1,
                    last_seen=seen_at,
                    memory_ids=(str(record.get("memory_id") or ""),),
                    sample=str(record.get("content") or "")[:160],
                )
                continue
            # The newest record carries the position to trust; older ones still
            # count as sightings, because seeing a thing twice is the evidence.
            newest = previous if previous.last_seen >= seen_at else MemoryCue(
                subject=subject,
                point=point,
                sightings=previous.sightings,
                last_seen=seen_at,
                memory_ids=previous.memory_ids,
                sample=previous.sample,
            )
            merged[subject] = MemoryCue(
                subject=subject,
                point=newest.point,
                sightings=previous.sightings + 1,
                last_seen=max(previous.last_seen, seen_at),
                memory_ids=previous.memory_ids + (str(record.get("memory_id") or ""),),
                sample=newest.sample,
            )
        return cls(cues=merged, skipped=skipped)

    # ----------------------------------------------------------------- reads
    def unseen(self, visible: Iterable[str] = ()) -> list[MemoryCue]:
        """Cues for things she cannot see right now, most-seen first."""
        seen = {str(label) for label in visible}
        return sorted(
            (cue for name, cue in self.cues.items() if name not in seen),
            key=lambda cue: (cue.sightings, cue.last_seen),
            reverse=True,
        )

    def best_unseen(self, visible: Iterable[str] = ()) -> MemoryCue | None:
        ranked = self.unseen(visible)
        return ranked[0] if ranked else None

    def get(self, subject: str) -> MemoryCue | None:
        return self.cues.get(subject)

    def __len__(self) -> int:
        return len(self.cues)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cues": [cue.to_dict() for cue in self.unseen()],
            "subjects": sorted(self.cues),
            "skipped": self.skipped,
        }
