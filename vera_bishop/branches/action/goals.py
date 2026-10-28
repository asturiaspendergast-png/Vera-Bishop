"""Action — standing goals (the intention ledger).

Every other part of the tree answers "what is happening?" or "what did that
mean?". This module answers a different question: **what is she in the middle
of doing?**

A goal is deliberately small. It names one subject she can perceive, one of two
safe actions (``look`` or ``move``), where it came from, and when it stops
being worth pursuing. Up to three can be open at once, because a mind with
twenty intentions has none. A goal that is neither completed nor closed
inside its window is *abandoned*, not silently forgotten: the record says so.

Two boundaries are load-bearing:

* **Goals cannot touch or consume.** The ledger refuses any other action, so an
  intention can never bypass reinforcement's reliability gate or the cognition
  scaffold's causal demotion. A goal may observe or travel; it may not reach
  out and get hurt.
* **Goals trust only a point flagged true.** A ``look`` goal is due only while
  its subject is visible. A ``move`` goal is due while the subject is visible
  and further away than :data:`REACH`, **or** while the point ledger's last
  flag for it is ``known:true``. A point flagged false is never walked to: that
  is the difference between remembering a place and believing it. A point with
  no record is not trusted either.

There is no wall clock. Creation, deadlines, pursuit and abandonment all use
the loop's tick number, so two ledgers fed the same calls are identical. The
ledger is persisted (``intentions.json``) with the same atomic write the other
learned stores use; a restart keeps the goal, its deadline and its progress.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

SAVE_NAME = "intentions.json"
FORMAT_VERSION = 1

#: The only actions a goal may ask for. Contact and consumption are excluded on
#: purpose: a standing intention must not become a way around a learned gate.
GOAL_ACTIONS = ("look", "move")

#: How close counts as arrived. The executive's own contact rule uses 0.9; this
#: is stricter, so "go to the thing" ends standing beside it, not on top of it.
REACH = 0.6

#: A goal below this energy waits. Rule 1 of the executive rests her below 0.2;
#: between the two, a goal is not worth spending the last of her strength on.
MIN_ENERGY = 0.25

#: Default window, in ticks. Long enough to cross the starting room at walking
#: speed, short enough that an unreachable goal is given up within a minute of
#: ticks instead of shadowing every decision for the rest of the run.
DEFAULT_TTL = 80

#: Closed goals are history; open ones are never pruned.
MAX_HISTORY = 64

#: A goal derived from memory is a guess about what matters, so it gets a
#: shorter window than a host's explicit intention: 40 ticks is long enough to
#: cross the room and look, and short enough that a wrong guess gets out of the
#: way. The subject then cools down for 120 ticks, so one summary cannot become
#: a treadmill of identical intentions.
DERIVED_TTL = 40
DERIVE_COOLDOWN = 120

#: Only a recent summary is worth acting on. A pattern last seen a hundred
#: ticks ago describes who she was, not where she is.
DERIVE_FRESHNESS = 60

#: The consolidator's own support floor. A subject that did not qualify for a
#: summary cannot qualify for a goal either.
DERIVE_MIN_SUPPORT = 5

#: Labels that are events or places of speech rather than things in the room.
#: Deriving "go to warning" would be a category error, not an intention.
SKIP_SUBJECTS = frozenset({"body", "memory", "warning", "contradiction",
                           "surroundings", "someone", "room"})

OPEN, DONE, ABANDONED = "open", "done", "abandoned"


def _name(value: Any, *, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def _bare(label: str) -> str:
    """``sight:coin`` and ``coin`` name the same subject."""
    return str(label).split(":", 1)[-1].strip()


def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return ((float(a[0]) - float(b[0])) ** 2 + (float(a[1]) - float(b[1])) ** 2) ** 0.5


@dataclass
class StandingGoal:
    """One intention, with its origin, its window and its outcome."""

    goal_id: str
    statement: str
    source: str
    action: str
    target: str
    created_tick: int
    deadline_tick: int
    status: str = OPEN
    progress: int = 0
    last_tick: int = 0

    def __post_init__(self) -> None:
        self.goal_id = _name(self.goal_id, field_name="goal_id")
        self.statement = _name(self.statement, field_name="statement")
        self.source = _name(self.source, field_name="source")
        self.action = str(self.action).strip().lower()
        if self.action not in GOAL_ACTIONS:
            raise ValueError(
                f"goals may only {', '.join(GOAL_ACTIONS)}; {self.action!r} would "
                "let an intention bypass a learned safety gate")
        self.target = _bare(_name(self.target, field_name="target"))
        self.created_tick = int(self.created_tick)
        self.deadline_tick = int(self.deadline_tick)
        if self.status not in (OPEN, DONE, ABANDONED):
            raise ValueError(f"unknown goal status {self.status!r}")
        self.progress = max(0, int(self.progress))
        self.last_tick = int(self.last_tick)

    @property
    def open(self) -> bool:
        return self.status == OPEN

    def to_dict(self) -> dict[str, Any]:
        return {
            "goal_id": self.goal_id,
            "statement": self.statement,
            "source": self.source,
            "action": self.action,
            "target": self.target,
            "created_tick": self.created_tick,
            "deadline_tick": self.deadline_tick,
            "status": self.status,
            "progress": self.progress,
            "last_tick": self.last_tick,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "StandingGoal":
        return cls(
            goal_id=data["goal_id"],
            statement=data["statement"],
            source=data["source"],
            action=data["action"],
            target=data["target"],
            created_tick=int(data.get("created_tick", 0)),
            deadline_tick=int(data.get("deadline_tick", 0)),
            status=data.get("status", OPEN),
            progress=int(data.get("progress", 0)),
            last_tick=int(data.get("last_tick", 0)),
        )


@dataclass
class GoalLedger:
    """Up to ``max_open`` intentions, ordered by age, on the tick clock."""

    goals: list[StandingGoal] = field(default_factory=list)
    max_open: int = 3
    ttl: int = DEFAULT_TTL
    last_tick: int = 0
    #: Summary of the last :meth:`advance`, for telemetry only.
    last: dict[str, Any] = field(default_factory=dict)
    #: Subject -> tick it was last turned into a derived goal. This is part of
    #: the state, not telemetry: a restart must not re-derive the same intention
    #: immediately, and a lost goal write must not forget that it existed.
    derived: dict[str, int] = field(default_factory=dict)
    #: Where the ledger lives between processes; not part of its state.
    path: str | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.max_open < 1:
            raise ValueError("max_open must be >= 1")
        if self.ttl < 1:
            raise ValueError("ttl must be >= 1")

    # -- writing ---------------------------------------------------------------
    def add(
        self,
        statement: str,
        *,
        source: str,
        action: str,
        target: str,
        tick: int,
        ttl: int | None = None,
    ) -> StandingGoal | None:
        """Add an intention, or return ``None`` when the ledger is full.

        The identity is ``action:target:created_tick``, so calling this twice
        for the same goal on the same tick returns the first one instead of
        creating a twin. A closed goal with the same identity is also returned
        unchanged: a replay must not resurrect what was finished or abandoned.
        Re-adding after a later tick is a new intention, which is the point.
        """
        action = str(action).strip().lower()
        target = _bare(_name(target, field_name="target"))
        if action not in GOAL_ACTIONS:
            raise ValueError(
                f"goals may only {', '.join(GOAL_ACTIONS)}; {action!r} refused")
        now = int(tick)
        goal_id = f"{action}:{target}:{now}"
        existing = self.get(goal_id)
        if existing is not None:
            return existing
        if len(self.open_goals()) >= self.max_open:
            return None
        goal = StandingGoal(
            goal_id=goal_id,
            statement=statement,
            source=source,
            action=action,
            target=target,
            created_tick=now,
            deadline_tick=now + int(ttl if ttl is not None else self.ttl),
            last_tick=now,
        )
        self.goals.append(goal)
        self.last_tick = max(self.last_tick, now)
        self._prune()
        return goal

    def complete(self, goal_id: str, tick: int) -> bool:
        goal = self.get(goal_id)
        if goal is None or not goal.open:
            return False
        goal.status = DONE
        goal.last_tick = int(tick)
        goal.progress += 1
        return True

    def abandon(self, goal_id: str, tick: int) -> bool:
        goal = self.get(goal_id)
        if goal is None or not goal.open:
            return False
        goal.status = ABANDONED
        goal.last_tick = int(tick)
        return True

    def _prune(self) -> None:
        """Keep history bounded without ever dropping a live intention."""
        while len(self.goals) > MAX_HISTORY:
            index = next((i for i, g in enumerate(self.goals) if not g.open), None)
            if index is None:
                return
            del self.goals[index]

    # -- reading ---------------------------------------------------------------
    def get(self, goal_id: str) -> StandingGoal | None:
        for goal in self.goals:
            if goal.goal_id == goal_id:
                return goal
        return None

    def open_goals(self) -> list[StandingGoal]:
        """Live intentions, oldest first, ties broken by identity."""
        return sorted((g for g in self.goals if g.open),
                      key=lambda g: (g.created_tick, g.goal_id))

    def due(
        self,
        tick: int,
        *,
        energy: float,
        visible: Mapping[str, tuple[float, float] | None],
        position: tuple[float, float],
        remembered: Mapping[str, tuple[float, float]] | None = None,
    ) -> StandingGoal | None:
        """The oldest intention whose preconditions hold right now, or ``None``.

        Preconditions are read, never mutated: low energy defers every goal, a
        ``look`` goal needs its subject in view, and a ``move`` goal needs a
        point it may trust — the subject in view and out of reach, or a
        remembered point whose last known flag is true. ``remembered`` must
        therefore contain only trusted points; the loop passes
        :meth:`PointLedger.trusted` and nothing else. A goal that fails these
        waits; :meth:`advance` decides when waiting has gone on long enough.
        """
        if float(energy) < MIN_ENERGY:
            return None
        trusted = remembered or {}
        for goal in self.open_goals():
            point = visible.get(goal.target)
            if point is None:
                point = trusted.get(goal.target)
            if goal.action == "look":
                if goal.target in visible:
                    return goal
                continue
            if point is not None and _distance(position, point) > REACH:
                return goal
        return None

    def advance(
        self,
        tick: int,
        *,
        position: tuple[float, float],
        visible: Mapping[str, tuple[float, float] | None],
        pursued: str | None = None,
        remembered: Mapping[str, tuple[float, float]] | None = None,
        missing: Iterable[str] = (),
    ) -> dict[str, Any]:
        """Close what finished, count what continued, abandon what expired.

        ``pursued`` is the goal the executive actually acted on this tick. A
        ``look`` goal is done the moment it is looked at. A ``move`` goal is
        done on arrival, however she got there. Everything still open past its
        deadline is abandoned with a reason, on the same clock that opened it.
        """
        now = int(tick)
        self.last_tick = max(self.last_tick, now)
        completed: list[str] = []
        abandoned: list[str] = []
        progressed: list[str] = []
        gone = {str(subject) for subject in missing}
        trusted = remembered or {}

        for goal in self.open_goals():
            point = visible.get(goal.target)
            if point is None:
                point = trusted.get(goal.target)
            if goal.action == "move" and goal.target in gone:
                # The point was trusted and is empty. Give the intention up
                # now; persistence is not the same as refusing evidence.
                self.abandon(goal.goal_id, now)
                abandoned.append(goal.goal_id)
                continue
            if goal.action == "look" and pursued == goal.goal_id:
                self.complete(goal.goal_id, now)
                completed.append(goal.goal_id)
                continue
            if goal.action == "move" and point is not None and _distance(position, point) <= REACH:
                self.complete(goal.goal_id, now)
                completed.append(goal.goal_id)
                continue
            if pursued == goal.goal_id and goal.last_tick < now:
                # Guarded by the clock so a tick replayed after a crash advances
                # progress once, not twice.
                goal.progress += 1
                goal.last_tick = now
                progressed.append(goal.goal_id)
            if goal.open and now > goal.deadline_tick:
                self.abandon(goal.goal_id, now)
                abandoned.append(goal.goal_id)

        self.last = {
            "tick": now,
            "pursued": pursued,
            "completed": completed,
            "abandoned": abandoned,
            "progressed": progressed,
        }
        return dict(self.last)

    # -- inspection / persistence ---------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        counts = {OPEN: 0, DONE: 0, ABANDONED: 0}
        for goal in self.goals:
            counts[goal.status] += 1
        return {
            "open": [g.to_dict() for g in self.open_goals()],
            "counts": counts,
            "max_open": self.max_open,
            "ttl": self.ttl,
            "last": dict(self.last),
            "derived": {subject: tick for subject, tick in sorted(self.derived.items())},
            "store": self.path,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": FORMAT_VERSION,
            "max_open": self.max_open,
            "ttl": self.ttl,
            "last_tick": self.last_tick,
            # Additive since format 1: older files simply have no derivations.
            "derived": {subject: tick for subject, tick in sorted(self.derived.items())},
            "goals": [g.to_dict() for g in self.goals],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *,
                  path: str | Path | None = None) -> "GoalLedger":
        if int(data.get("version", 0)) != FORMAT_VERSION:
            raise ValueError(f"unsupported intentions format {data.get('version')!r}")
        ledger = cls(
            max_open=int(data.get("max_open", 3)),
            ttl=int(data.get("ttl", DEFAULT_TTL)),
            last_tick=int(data.get("last_tick", 0)),
            derived={str(subject): int(tick)
                     for subject, tick in dict(data.get("derived", {})).items()},
            path=str(path) if path is not None else None,
        )
        seen: set[str] = set()
        for raw in data.get("goals", []):
            goal = StandingGoal.from_dict(raw)
            if goal.goal_id in seen:
                continue
            seen.add(goal.goal_id)
            ledger.goals.append(goal)
        ledger._prune()
        return ledger

    def save(self, path: str | Path | None = None) -> Path | None:
        target = Path(path) if path else (Path(self.path) if self.path else None)
        if target is None:
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), indent=1, sort_keys=True, ensure_ascii=False)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(payload, encoding="utf-8")
        os.replace(temporary, target)
        return target

    @classmethod
    def open(cls, home: str | Path | None = None, **kwargs: Any) -> "GoalLedger":
        if home is None:
            return cls(**kwargs)
        path = Path(home) / SAVE_NAME
        if not path.is_file():
            return cls(path=str(path), **kwargs)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data, path=path)


@dataclass
class GoalDerivation:
    """Turn a consolidated pattern into at most one intention at a time.

    The gap this closes: consolidation wrote summaries and the executive could
    use them (a familiar subject stopped being a destination), but nothing ever
    *asked her to do* anything with a memory. A goal now comes from her own
    history rather than only from a host.

    The selection rule is deliberately small and total:

    * only a summary with support at least :data:`DERIVE_MIN_SUPPORT`, last
      seen within :data:`DERIVE_FRESHNESS` ticks, whose subject is visible now
      **or** has a point the ledger flags ``known:true``. A remembered point is
      trusted only while that flag holds; a false point is never proposed, and
      neither is one with no record;
    * never a subject already open, never an event label (``warning``,
      ``memory``) and never a namespaced label (``room:window``); the ledger
      only speaks in things in front of her;
    * one per call (one tick), so consolidation cannot flood the ladder;
    * the ledger's own ``max_open`` is the hard bound, and a subject cools down
      for :data:`DERIVE_COOLDOWN` ticks after it has been used.

    Deterministic: ties are broken by support, then recency, then name, and the
    clock is the tick, never the wall.
    """

    cooldown: int = DERIVE_COOLDOWN
    ttl: int = DERIVED_TTL
    freshness: int = DERIVE_FRESHNESS
    minimum_support: int = DERIVE_MIN_SUPPORT
    last: dict[str, Any] = field(default_factory=dict)

    def derive(
        self,
        ledger: GoalLedger,
        summaries: Iterable[Any],
        *,
        tick: int,
        visible: Mapping[str, tuple[float, float] | None],
        position: tuple[float, float],
        remembered: Mapping[str, tuple[float, float]] | None = None,
    ) -> StandingGoal | None:
        """Add one intention learned from memory, or explain why none was added.

        ``remembered`` must be exactly the point ledger's trusted points. It is
        what lets a goal be about something she cannot see without letting a
        stale coordinate become an intention.
        """
        now = int(tick)
        trusted = remembered or {}
        self.last = {"tick": now, "goal": None, "reason": ""}
        if len(ledger.open_goals()) >= ledger.max_open:
            self.last["reason"] = "ledger full"
            return None

        open_targets = {goal.target for goal in ledger.open_goals()}
        best: tuple[tuple[int, int, str], Any, tuple[float, float]] | None = None
        for summary in summaries or ():
            subject = str(getattr(summary, "subject", ""))
            support = int(getattr(summary, "support", 0))
            last_seen = int(getattr(summary, "last_tick", 0))
            if not subject or subject in SKIP_SUBJECTS or ":" in subject:
                continue
            if subject in open_targets:
                continue
            point = visible.get(subject)
            if point is None:
                # Not in view: only a point the ledger still flags true may be
                # walked to. Standing on the point and seeing nothing is a
                # falsification, not an intention to go there again.
                point = trusted.get(subject)
                if point is None or _distance(position, point) <= REACH:
                    continue
            if support < self.minimum_support:
                continue
            if now - last_seen > self.freshness:
                continue
            if ledger.derived.get(subject, -(10 ** 9)) + self.cooldown > now:
                continue
            key = (-support, -last_seen, subject)
            if best is None or key < best[0]:
                best = (key, summary, point)

        if best is None:
            self.last["reason"] = "no qualifying summary"
            return None

        summary = best[1]
        subject = str(summary.subject)
        point = best[2]
        seen_now = subject in visible
        action = "move" if _distance(position, point) > REACH else "look"
        goal = ledger.add(
            f"check on {subject} (known from {int(summary.support)} sightings)",
            source="consolidation",
            action=action,
            target=subject,
            tick=now,
            ttl=self.ttl,
        )
        if goal is None:
            self.last["reason"] = "ledger refused the intention"
            return None
        ledger.derived[subject] = now
        self.last = {
            "tick": now,
            "goal": goal.goal_id,
            "subject": subject,
            "action": action,
            "support": int(summary.support),
            "remembered": not seen_now,
            "reason": (f"{subject} was consolidated from {int(summary.support)} "
                       f"sightings and is "
                       + ("visible" if seen_now else
                          f"remembered at ({point[0]:.1f}, {point[1]:.1f}) and flagged true")
                       + "; intention derived"),
        }
        return goal
