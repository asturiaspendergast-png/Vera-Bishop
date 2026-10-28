"""Expression — the body's own record.

Position, energy, pose and damage are process-local until they are written down.
Before this store existed, a restarted Vera woke at ``(1.0, 1.0)`` with a full
battery and no scars, whatever had just happened to her: a burn survived as
evidence and a lesson, but not as a limp.

``body.json`` is part of the tick's committed state. The save order in
``VeraLoop.tick`` is a crash contract, not tidiness, and since 5.2.16 it is
enforced by one journal rather than by a sequence of separate renames:

1. **stage** — every store's next content is rendered into ``tick.json`` and
   that file is renamed into place (``trunk/commit.py``). This is the commit
   point of the whole tick, body included.
2. **apply** — ``causal.json``, ``body.json``, ``memory_lifecycle.json``,
   ``reinforcement.json``, ``adaptation.json``, ``association.json``,
   ``contradictions.json``, ``consolidation.json``, ``intentions.json`` and
   ``points.json`` are written from the staged text.
3. **clear** — the journal is unlinked after the last file lands.

A crash before staging leaves the previous tick whole and no journal: the tick
did not happen. A crash during the apply leaves the journal, and
``vera_bishop.build()`` replays it before opening any store, so the body cannot
end up at a tick whose memory records were lost — the gap this store's earlier
docstring recorded. Replaying a staged journal twice writes the same bytes,
because each entry is a full snapshot rather than a delta.

The replay of an *uncommitted* tick is still not guaranteed to make the same
choice — habituation, the attention lattice and "recently seen" are
deliberately per-run, and persisting them would make a restart repeat an old
attention instead of looking at the room she is in now — but causal evidence is
keyed by ``(source, timestamp, polarity)`` and ``CausalModel.observe`` rejects
the duplicate, so a repeated burn is recorded once. A derived goal remains
recoverable even if a whole tick were lost: the summaries survive in
``consolidation.json`` and ``GoalDerivation`` proposes the intention again on
the following tick.

Format version 1 stores the tick, the six body fields and the injury list.
Heal times are absolute tick numbers, so a restarted sprain keeps the schedule
it was given. Any other version is refused rather than half-read.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from ...bark.contracts import BodyState
from .anatomy import Anatomy, Injury, Severity

SAVE_NAME = "body.json"
FORMAT_VERSION = 1


@dataclass
class BodyStore:
    """Where she was, how much she had left, and what was broken."""

    path: str | Path | None = None
    loaded: bool = False
    tick: int = 0
    x: float = 1.0
    y: float = 1.0
    facing: float = 0.0
    energy: float = 0.85
    arousal: float = 0.3
    pose: str = "idle"
    #: The actuator's own clock. Healing is scheduled against it, so it has to
    #: survive with the injuries or a restarted sprain would wait forever for a
    #: tick it has already passed.
    actor_tick: int = 0
    injuries: list[Injury] = field(default_factory=list)

    # ------------------------------------------------------------- snapshot
    def to_dict(self, body: BodyState, anatomy: Anatomy, tick: int,
                actor_tick: int | None = None) -> dict[str, Any]:
        """The whole body at ``tick``, in a deterministic order."""
        return {
            "version": FORMAT_VERSION,
            "tick": int(tick),
            "actor_tick": int(tick if actor_tick is None else actor_tick),
            "body": {
                "x": round(float(body.x), 6),
                "y": round(float(body.y), 6),
                "facing": round(float(body.facing), 6),
                "energy": round(float(body.energy), 6),
                "arousal": round(float(body.arousal), 6),
                "pose": str(body.pose),
            },
            "injuries": [injury.to_dict() for injury in anatomy.injuries],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, path: str | Path | None = None) -> "BodyStore":
        if int(data.get("version", 0)) != FORMAT_VERSION:
            raise ValueError(f"unsupported body format {data.get('version')!r}")
        body = data.get("body", {})
        injuries: list[Injury] = []
        for raw in data.get("injuries", []):
            injuries.append(Injury(
                joint=str(raw["joint"]),
                severity=Severity(str(raw["severity"])),
                tick=int(raw.get("tick", 0)),
                grade=int(raw.get("grade", 1)),
                healed_at=(None if raw.get("healed_at") is None else int(raw["healed_at"])),
                healed=bool(raw.get("healed", False)),
                note=str(raw.get("note", "")),
            ))
        return cls(
            path=path,
            loaded=True,
            tick=int(data.get("tick", 0)),
            actor_tick=int(data.get("actor_tick", data.get("tick", 0))),
            x=float(body.get("x", 1.0)),
            y=float(body.get("y", 1.0)),
            facing=float(body.get("facing", 0.0)),
            energy=float(body.get("energy", 0.85)),
            arousal=float(body.get("arousal", 0.3)),
            pose=str(body.get("pose", "idle")),
            injuries=injuries,
        )

    # ---------------------------------------------------------------- write
    def commit(self, body: BodyState, anatomy: Anatomy, tick: int,
               *, actor_tick: int | None = None) -> Path | None:
        """Atomically make ``tick`` the tick that happened."""
        target = Path(self.path) if self.path else None
        if target is None:
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(body, anatomy, tick, actor_tick),
                             indent=1, sort_keys=True, ensure_ascii=False)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(payload, encoding="utf-8")
        os.replace(temporary, target)
        return target

    def restore(self, body: BodyState, anatomy: Anatomy, actor: Any | None = None) -> bool:
        """Put the stored body back into the live one. False when nothing was read."""
        if not self.loaded:
            return False
        if actor is not None:
            actor.tick = max(int(getattr(actor, "tick", 0)), self.actor_tick)
        body.x = self.x
        body.y = self.y
        body.facing = self.facing
        body.energy = self.energy
        body.arousal = self.arousal
        body.pose = self.pose
        anatomy.injuries = list(self.injuries)
        anatomy.tick = max(anatomy.tick, self.tick)
        return True

    # ----------------------------------------------------------------- read
    @classmethod
    def open(cls, home: str | Path | None = None) -> "BodyStore":
        """Load ``body.json`` from ``home`` if it is there; otherwise start fresh."""
        if home is None:
            return cls()
        path = Path(home) / SAVE_NAME
        if not path.is_file():
            return cls(path=str(path))
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data, path=str(path))
