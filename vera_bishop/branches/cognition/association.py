"""Cognition — what tends to follow what.

Recovered module 106 is a general association model with evidence timestamps
and decay. This is its behaviour rewritten for the one thing the tick needs:
after an action that reached out of her body, remember which subject produced
which outcome. ``tea -> burn`` and ``knife -> cut`` are the useful links; a
warm cup is not.

The table is deliberately separate from reinforcement. Reinforcement answers
*"should I do this action to this thing again?"* and lives in learning/.
Association answers *"what does this thing usually do?"* and is used for
speech: a thing with a painful history gets a warning instead of a silent
approach. That is why one can warn while the other avoids.

No wall clock, no decay thread. Each tick is observed once; a duplicate tick is
ignored, and a restart restores the counts. The original module is not
imported; it remains the reference in ``archive_extract`` and is exercised by
``tools/recovery_smoke.py``.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

SAVE_NAME = "association.json"
FORMAT_VERSION = 1
DEFAULT_MAX_LINKS = 256

#: Outcomes that are worth a warning. A positive outcome is evidence too, but
#: it does not need saying out loud.
NEGATIVE_OUTCOMES = frozenset({"burn", "cut", "bitter"})


@dataclass
class Link:
    """One subject and what it has been seen to do."""

    subject: str
    outcome: str
    count: int = 1
    first_tick: int = 0
    last_tick: int = 0

    @property
    def strength(self) -> float:
        """A bounded retrieval score, not a probability: three observations saturate."""
        return round(min(1.0, self.count / 3.0), 4)

    def to_dict(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "outcome": self.outcome,
            "count": self.count,
            "first_tick": self.first_tick,
            "last_tick": self.last_tick,
            "strength": self.strength,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Link":
        return cls(
            subject=str(data["subject"]),
            outcome=str(data["outcome"]),
            count=max(1, int(data.get("count", 1))),
            first_tick=int(data.get("first_tick", 0)),
            last_tick=int(data.get("last_tick", 0)),
        )


class AssociationMemory:
    """Subject -> outcome counts, bounded and deterministic."""

    def __init__(
        self,
        *,
        path: str | Path | None = None,
        max_links: int = DEFAULT_MAX_LINKS,
    ) -> None:
        self.path = Path(path) if path else None
        self.max_links = max(1, int(max_links))
        self.links: dict[tuple[str, str], Link] = {}
        self.last_tick = -1
        self.observations = 0
        #: The tick journal owns the commit when the loop supplies one.
        self.autosave = True

    # ---------------------------------------------------------------- update
    def observe_tick(self, tick: int, subjects: Iterable[str], outcome: str) -> list[Link]:
        """Record one tick's subjects and outcome. A duplicate tick does nothing."""
        tick = int(tick)
        if tick <= self.last_tick:
            return []
        self.last_tick = tick
        outcome = str(outcome or "").strip().lower()
        if not outcome:
            return []
        changed: list[Link] = []
        for subject in sorted({str(subject).strip() for subject in subjects if str(subject).strip()}):
            self.observations += 1
            key = (subject, outcome)
            link = self.links.get(key)
            if link is None:
                link = Link(subject=subject, outcome=outcome,
                            first_tick=tick, last_tick=tick)
                self.links[key] = link
            else:
                link.count += 1
                link.last_tick = tick
            changed.append(link)
            self._enforce_capacity()
        if changed and self.autosave:
            self.save()
        return changed

    def _enforce_capacity(self) -> None:
        while len(self.links) > self.max_links:
            weakest = min(
                self.links.values(),
                key=lambda link: (link.count, link.last_tick, link.subject, link.outcome),
            )
            del self.links[(weakest.subject, weakest.outcome)]

    # ----------------------------------------------------------------- reads
    def warning_for(self, subject: str) -> str | None:
        """The most-supported painful outcome for this subject, if any."""
        candidates = [
            link for (name, outcome), link in self.links.items()
            if name == str(subject) and outcome in NEGATIVE_OUTCOMES
        ]
        if not candidates:
            return None
        best = max(candidates, key=lambda link: (link.count, link.last_tick, link.outcome))
        return best.outcome

    def warnings(self) -> dict[str, str]:
        """Every subject with a painful history, for the executive to consider."""
        out: dict[str, str] = {}
        for (subject, outcome) in self.links:
            if outcome not in NEGATIVE_OUTCOMES:
                continue
            current = out.get(subject)
            if current is None or self.links[(subject, outcome)].count > self.links[(subject, current)].count:
                out[subject] = outcome
        return out

    def strongest(self, subject: str) -> Link | None:
        candidates = [link for (name, _), link in self.links.items() if name == str(subject)]
        if not candidates:
            return None
        return max(candidates, key=lambda link: (link.count, link.last_tick, link.outcome))

    def snapshot(self) -> dict[str, Any]:
        top = sorted(self.links.values(),
                     key=lambda link: (-link.count, -link.last_tick, link.subject, link.outcome))[:8]
        return {
            "links": len(self.links),
            "observations": self.observations,
            "last_tick": self.last_tick,
            "top": [link.to_dict() for link in top],
            "warnings": dict(sorted(self.warnings().items())),
        }

    def __len__(self) -> int:
        return len(self.links)

    # ------------------------------------------------------------ persistence
    def to_dict(self) -> dict[str, Any]:
        return {
            "version": FORMAT_VERSION,
            "max_links": self.max_links,
            "last_tick": self.last_tick,
            "observations": self.observations,
            "links": [link.to_dict()
                      for _, link in sorted(self.links.items(),
                                            key=lambda item: item[0])],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *,
                  path: str | Path | None = None) -> "AssociationMemory":
        if int(data.get("version", 0)) != FORMAT_VERSION:
            raise ValueError(f"unsupported association format {data.get('version')!r}")
        store = cls(path=path, max_links=int(data.get("max_links", DEFAULT_MAX_LINKS)))
        store.last_tick = int(data.get("last_tick", -1))
        store.observations = int(data.get("observations", 0))
        for raw in data.get("links", ()):
            link = Link.from_dict(raw)
            store.links[(link.subject, link.outcome)] = link
        store._enforce_capacity()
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
    def open(cls, home: str | Path | None = None, **kwargs: Any) -> "AssociationMemory":
        if home is None:
            return cls(**kwargs)
        path = Path(home) / SAVE_NAME
        if not path.is_file():
            return cls(path=path, **kwargs)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data, path=path)
