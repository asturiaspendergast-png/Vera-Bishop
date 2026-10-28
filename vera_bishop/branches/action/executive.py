"""Action — the executive.

One place decides what Vera does. Everything upstream contributes evidence;
this file contributes a decision, and it always records why.

The rule order is deliberate and is the part worth reading: survival before
curiosity, curiosity before politeness, and never act on a conflicted claim.
"""
from __future__ import annotations

import math
from typing import Any, Iterable, Mapping

from ...bark.contracts import ActionType, Intent, Percept, PerceptSet
from ..cognition.mobius import ClaimStatus, Verdict
from ..memory.recollection import MemoryCue
from .goals import GoalLedger

THREAT_WORDS = ("sharp", "fire", "smoke", "knife", "edge", "growl", "crash", "alarm", "danger")


class Executive:
    """Chooses exactly one intent per tick."""

    def __init__(self, *, exploration_bias: float = 0.35,
                 rooms: dict[str, tuple[float, float]] | None = None) -> None:
        self.exploration_bias = exploration_bias
        self.rooms = rooms or {}
        self.speech_cooldown = 5
        self._last_spoke = -99
        self._last_speaker = ""
        self._repeat: tuple[tuple[str, str], int] = (("", ""), 0)
        self._wander_index = 0
        #: Subjects she has already walked back to. A remembered place is worth
        #: one return trip; without this she would pace between the same two
        #: points every time the thing stayed out of sight.
        self._returned: set[str] = set()
        #: Subjects she has already reached out and touched. One contact is
        #: enough to learn what a thing is like; repeating it is a habit.
        self._touched: set[str] = set()
        #: The live reliability table handed down by the loop. Read only; the
        #: learning branch owns the estimates.
        self._reliability_view: dict[str, float] = {}
        #: The learned exploration parameter. 0.55 is the unadapted default.
        self._exploration = 0.55
        #: Subject -> painful outcome, from the association branch.
        self._associations: dict[str, str] = {}
        #: Claims currently held open by the contradiction log.
        self._conflicts: set[str] = set()
        #: Subjects whose repetition has already been consolidated. A known
        #: thing is not worth walking toward again just because it is visible.
        self._known: set[str] = set()
        self._last_warned: dict[str, int] = {}
        #: Trusted points from the ledger, or ``None`` when there is no ledger.
        self._remembered: dict[str, tuple[float, float]] | None = None
        self.warning_cooldown = 20
        self.decisions: list[dict[str, Any]] = []
        #: Candidates the scaffold asked her to skip this tick, keyed by
        #: ``(action, subject)``. Read-only input; it can only remove a
        #: candidate the ladder was already about to offer.
        self._suppressed: dict[tuple[str, str], dict[str, Any]] = {}
        self._decision_tick = 0
        #: Which of those were actually reached and skipped, for telemetry. A
        #: suppression that no rule offered is not reported as having fired.
        self.last_demotions: list[dict[str, Any]] = []

    # ---------------------------------------------------------------- utils
    @staticmethod
    def _threat_source(percepts: list[Percept]) -> Percept | None:
        candidates = [p for p in percepts if any(w in p.label.lower() for w in THREAT_WORDS)]
        return max(candidates, key=lambda p: p.salience) if candidates else None

    def _record(self, intent: Intent, tick: int) -> Intent:
        pair = (intent.action.value, intent.target)
        if pair == self._repeat[0]:
            self._repeat = (pair, self._repeat[1] + 1)
        else:
            self._repeat = (pair, 1)
        self.decisions.append({"tick": tick, "action": intent.action.value,
                               "target": intent.target, "reason": intent.reason})
        if len(self.decisions) > 300:
            self.decisions = self.decisions[-300:]
        return intent

    def _stuck(self, action: ActionType, target: str) -> bool:
        """True when the same action on the same thing has repeated too often."""
        return self._repeat[0] == (action.value, target) and self._repeat[1] >= 3

    def _remembered_place(
        self,
        cues: Any,
        visible: set[str],
        position: tuple[float, float],
        trusted: Mapping[str, tuple[float, float]] | None = None,
    ) -> MemoryCue | None:
        """The best thing she remembers but cannot see, if a return trip is new.

        A cue for something already underfoot is dropped and marked, because
        walking to a place you are standing in is how a loop spins. When
        ``trusted`` is supplied it is the only set of points the ledger still
        flags true, and a cue outside it is not followed at all; ``None`` keeps
        the older caller's behaviour (a bare executive with no ledger).
        """
        ranked = sorted(cues or (), key=lambda cue: (cue.sightings, cue.last_seen), reverse=True)
        for cue in ranked:
            if trusted is not None and cue.subject not in trusted:
                continue
            if cue.subject in visible or cue.subject in self._returned:
                continue
            distance = math.hypot(position[0] - cue.point[0], position[1] - cue.point[1])
            if distance <= 0.75:
                self._returned.add(cue.subject)
                continue
            # One trip per subject, spent when it is used rather than on
            # arrival: a thing that comes back into view before she gets there
            # is not an absence, and should not leave the cue armed.
            self._returned.add(cue.subject)
            return cue
        return None

    def _reliability(self, action: ActionType, target: str, default: float = 0.5) -> float:
        """What she has learned about this act on this thing, if anything."""
        return self._reliability_view.get(f"{action.value}@{target}", default)

    def _demoted(self, action: ActionType, target: str) -> bool:
        """True when this exact candidate carries an active causal demotion.

        Skipping it lets the ladder fall through to the next rule it already
        had. Nothing is constructed here, so suppression cannot invent an
        action; it can only remove one candidate from consideration.
        """
        signal = self._suppressed.get((action.value, self._bare(target)))
        if signal is None:
            return False
        if len(self.last_demotions) < 8:
            self.last_demotions.append(
                {**signal, "observed_at": self._decision_tick}
            )
        return True

    @staticmethod
    def _bare(label: str) -> str:
        """``bitter:tea`` and ``sight:tea`` both name ``tea``."""
        return str(label).split(":", 1)[-1]

    def _next_room(self) -> tuple[str, tuple[float, float]] | None:
        if not self.rooms:
            return None
        names = list(self.rooms)
        name = names[self._wander_index % len(names)]
        return name, self.rooms[name]

    # --------------------------------------------------------------- decide
    def decide(
        self,
        *,
        tick: int,
        percepts: PerceptSet,
        attention: list[Percept],
        affect: dict[str, float],
        verdict: Verdict | None = None,
        body_position: tuple[float, float] = (0.0, 0.0),
        memory_hits: int = 0,
        cues: Any = (),
        rehearsal: Any = None,
        reliability: dict[str, float] | None = None,
        adaptation: dict[str, float] | None = None,
        associations: dict[str, str] | None = None,
        conflicts: Iterable[str] | None = None,
        known: Iterable[str] | None = None,
        suppressed: Mapping[tuple[str, str], Mapping[str, Any]] | None = None,
        goals: GoalLedger | None = None,
        remembered: Mapping[str, tuple[float, float]] | None = None,
        objection: Any = None,
    ) -> Intent:
        self._decision_tick = int(tick)
        # ``None`` means "no ledger": cues keep their old behaviour. An empty
        # mapping is a ledger with nothing trusted, and then nothing is.
        self._remembered = (dict(remembered) if remembered is not None else None)
        self._suppressed = {key: dict(value) for key, value in (suppressed or {}).items()}
        self.last_demotions = []
        self._reliability_view = reliability or {}
        self._exploration = float((adaptation or {}).get("exploration", 0.55))
        self._associations = dict(associations or {})
        self._conflicts = {str(claim) for claim in (conflicts or ())}
        self._known = {str(subject) for subject in (known or ())}
        #: Where each visible subject is, keyed by bare name, for goal lookups.
        visible_points = {
            self._bare(p.label): p.spatial
            for p in percepts.percepts
            if p.sense.value == "sight" and p.spatial is not None
        }
        energy = affect.get("energy", 1.0)
        caution = affect.get("caution", 0.4)
        curiosity = affect.get("curiosity", 0.5)
        sociability = affect.get("sociability", 0.5)

        # 1. Exhaustion overrides everything else. A tired system lies.
        if energy < 0.2:
            return self._record(Intent(ActionType.REST, reason=f"energy {energy:.2f} below floor",
                                       confidence=0.9), tick)

        # 2. A conflicted claim is not actionable. If the contradiction log has
        # it open, say so rather than silently staring: a refusal is a behaviour
        # the tick can be held to, and it is evidence that the log is doing work.
        if verdict is not None and (verdict.status is ClaimStatus.CONFLICTED
                                    or verdict.claim in self._conflicts):
            if verdict.claim in self._conflicts:
                return self._record(Intent(
                    ActionType.SPEAK,
                    target="contradiction",
                    parameters={"claim": verdict.claim},
                    reason=(f"claim {verdict.claim!r} is held open between traversals; "
                            "refusing to act on it"),
                    confidence=0.4,
                ), tick)
            return self._record(Intent(
                ActionType.LOOK,
                target="surroundings",
                reason=f"claim {verdict.claim!r} conflicted between traversals; re-observing",
                confidence=0.4,
            ), tick)

        threat = self._threat_source(attention or percepts.percepts)
        appraisal_threat = affect.get("threat", 0.0)

        # 3. Something dangerous and she is frightened enough to move.
        if threat is not None and (appraisal_threat > 0.35 or caution > 0.55):
            away, where = self._away_from(threat, body_position)
            return self._record(Intent(
                ActionType.MOVE,
                target=where,
                parameters={"x": away[0], "y": away[1]},
                reason=f"{threat.label} reads as a threat; retreating to {where}",
                confidence=0.7,
            ), tick)

        # 4. Someone is talking to her.
        voices = [p for p in percepts.percepts if p.label.startswith("voice:")]
        fresh_voice = [
            p for p in voices
            if p.label != self._last_speaker or (tick - self._last_spoke) > self.speech_cooldown
        ]
        if fresh_voice and sociability > 0.3:
            speaker = max(fresh_voice, key=lambda p: p.salience).label.split(":", 1)[1]
            self._last_spoke = tick
            self._last_speaker = f"voice:{speaker}"
            return self._record(Intent(
                ActionType.SPEAK,
                target=speaker,
                parameters={"text": ""},
                reason=f"heard {speaker}; answering is the useful act",
                confidence=0.65,
            ), tick)

        # 4b. A memory that has lost detail is worth saying out loud. Rehearsal
        # held inside her head is invisible; spoken, it is both a behaviour and
        # evidence that the memory is doing work. Once per record per level —
        # repeating the same half-remembered sentence is not rehearsal, it is a
        # stuck loop.
        if (rehearsal is not None and getattr(rehearsal, "level", 0) > 0
                and (tick - self._last_spoke) > self.speech_cooldown):
            self._last_spoke = tick
            return self._record(Intent(
                ActionType.SPEAK,
                target="memory",
                parameters={"text": ""},
                reason=(f"memory: {rehearsal.level_name} of {rehearsal.content!r} "
                        f"is thin; saying it rehearses it"),
                confidence=0.5,
            ), tick)

        # 4c. A thing with a painful history is worth naming before it is
        # approached. Association is about the subject, not the action, so it
        # can warn even when reinforcement has already learned to avoid it.
        if self._associations:
            for percept in attention:
                name = self._bare(percept.label)
                outcome = self._associations.get(name)
                if not outcome:
                    continue
                if tick - self._last_warned.get(name, -999) <= self.warning_cooldown:
                    continue
                self._last_warned[name] = tick
                return self._record(Intent(
                    ActionType.SPEAK,
                    target="warning",
                    parameters={"subject": name, "outcome": outcome},
                    reason=f"association: {name} is linked to {outcome}; warning before approach",
                    confidence=0.5,
                ), tick)

        # 4d. A point she trusted was empty. The ledger has already flipped the
        # flag; saying it out loud is the observable part of no longer trusting
        # it. This sits above the standing intention below because evidence
        # that a place is not what she remembered outranks routine.
        if objection is not None and (tick - self._last_spoke) > self.speech_cooldown:
            self._last_spoke = tick
            return self._record(Intent(
                ActionType.SPEAK,
                target="deception",
                parameters={"subject": objection.subject,
                            "x": objection.x, "y": objection.y,
                            "was_tick": objection.was_tick},
                reason=(f"deception: {objection.subject} was at "
                        f"({objection.x:.1f}, {objection.y:.1f}) since tick "
                        f"{objection.was_tick} and is not there now"),
                confidence=0.55,
            ), tick)

        # 4e. A standing intention that is due. This is the one rule that is
        # not a reaction: it says what she is in the middle of doing. It sits
        # after survival (1-3), social obligations (4-4c) and an objection
        # (4d), and before exploration (5 onward). The ledger offers only look
        # and move, so an intention cannot reach past reinforcement's gate or a
        # causal demotion. A goal whose preconditions fail is simply not offered.
        if goals is not None:
            goal = goals.due(tick, energy=energy, visible=visible_points,
                             position=body_position, remembered=self._remembered)
            if goal is not None:
                point = visible_points.get(goal.target)
                if point is None and self._remembered is not None:
                    point = self._remembered.get(goal.target)
                label = next((p.label for p in percepts.percepts
                              if self._bare(p.label) == goal.target), goal.target)
                parameters: dict[str, Any] = {"goal": goal.goal_id}
                if point is not None:
                    parameters.update({"x": point[0], "y": point[1]})
                return self._record(Intent(
                    ActionType.LOOK if goal.action == "look" else ActionType.MOVE,
                    target=label,
                    parameters=parameters,
                    reason=f"goal: {goal.statement} (source {goal.source})",
                    confidence=0.6 if goal.action == "look" else 0.5,
                ), tick)

        # 5. Something new and she is curious about it.
        novel = [p for p in attention if p.novelty >= 0.6]
        if novel and curiosity > 0.35:
            target = max(novel, key=lambda p: (p.salience, p.novelty))
            intent = Intent(ActionType.LOOK, target=target.label,
                            reason=f"{target.label} is new (novelty {target.novelty:.2f})",
                            confidence=0.55)
            if target.spatial:
                intent.parameters = {"x": target.spatial[0], "y": target.spatial[1]}
            return self._record(intent, tick)

        # 6. Something consumable in reach. If the same thing has burned her
        # before, the lesson is in the table and the cup is left alone: this is
        # the one place where persisted learning changes what she does.
        for percept in percepts.percepts:
            if percept.sense.value == "taste":
                name = percept.label.split(":", 1)[-1]
                if self._reliability(ActionType.CONSUME, name) < 0.4:
                    continue
                if self._demoted(ActionType.CONSUME, name):
                    continue
                return self._record(Intent(
                    ActionType.CONSUME, target=name,
                    reason=f"{name} is present and pleasant enough to take",
                    confidence=0.6,
                ), tick)

        # 6a. A visible thing within reach, not yet touched. Contact is how the
        # world gets to say no — a hot kettle, a sharp edge — and it is the only
        # action that can produce a real joint injury. One touch per subject;
        # a thing she has learned to regret is not touched again.
        if curiosity > 0.45 and self._exploration >= 0.3:
            for percept in attention:
                if percept.sense.value != "sight" or percept.spatial is None:
                    continue
                name = percept.label.split(":", 1)[-1]
                if name in self._touched:
                    continue
                distance = math.hypot(body_position[0] - percept.spatial[0],
                                      body_position[1] - percept.spatial[1])
                if distance > 0.9:
                    continue
                if self._demoted(ActionType.TOUCH, name):
                    continue
                self._touched.add(name)
                if self._reliability(ActionType.TOUCH, name) < 0.4:
                    continue
                return self._record(Intent(
                    ActionType.TOUCH, target=name,
                    parameters={"x": percept.spatial[0], "y": percept.spatial[1]},
                    reason=f"{name} is within reach; contact is how she learns what it is",
                    confidence=0.45,
                ), tick)

        # 6b. Something she has seen before and cannot see now. This is memory
        # doing work rather than being counted: the cue carries a point she
        # actually observed, and the reason says how many sightings support it.
        visible_labels = {p.label for p in percepts.percepts}
        cue = self._remembered_place(cues, visible_labels, body_position,
                                     trusted=self._remembered)
        if cue is not None and curiosity > 0.3:
            return self._record(Intent(
                ActionType.MOVE,
                target=cue.subject,
                parameters={"x": cue.point[0], "y": cue.point[1]},
                reason=(f"memory: last saw {cue.subject} at "
                        f"({cue.point[0]:.1f}, {cue.point[1]:.1f}), "
                        f"{cue.sightings} sighting(s)"),
                confidence=min(0.55, 0.3 + 0.04 * cue.sightings),
            ), tick)

        # 7. Nothing pressing: either approach something visible, or explore.
        # A subject already consolidated as familiar is not a destination; the
        # summary is doing work here, not merely existing in the Codex.
        visible = [p for p in attention
                   if p.sense.value == "sight" and self._bare(p.label) not in self._known]
        if visible:
            target = max(visible, key=lambda p: p.salience)
            if target.spatial and self._stuck(ActionType.LOOK, target.label):
                # Dwell breaker: staring is not perceiving. Go and look elsewhere.
                self._wander_index += 1
                room = self._next_room()
                if room:
                    name, point = room
                    return self._record(Intent(
                        ActionType.MOVE, target=f"room:{name}",
                        parameters={"x": point[0], "y": point[1]},
                        reason=f"seen enough of {target.label}; walking to {name}",
                        confidence=0.45,
                    ), tick)
            if target.spatial:
                here = (body_position[0] - target.spatial[0]) ** 2 + (body_position[1] - target.spatial[1]) ** 2
                if here <= 0.36:
                    # Already there. Re-walking to a thing you are standing
                    # beside is how a loop spins forever without doing anything.
                    return self._record(Intent(
                        ActionType.LOOK, target=target.label,
                        parameters={"x": target.spatial[0], "y": target.spatial[1]},
                        reason=f"already beside {target.label}; looking instead of walking",
                        confidence=0.5,
                    ), tick)
                if curiosity * (0.4 + self._exploration) > self.exploration_bias:
                    return self._record(Intent(
                        ActionType.MOVE, target=target.label,
                        parameters={"x": target.spatial[0], "y": target.spatial[1]},
                        reason=f"moving toward {target.label} to see it properly",
                        confidence=0.5,
                    ), tick)

        self._wander_index += 1
        room = self._next_room()
        if room:
            name, point = room
            return self._record(Intent(
                ActionType.MOVE, target=f"room:{name}",
                parameters={"x": point[0], "y": point[1]},
                reason=f"nothing salient; exploring {name}",
                confidence=0.35,
            ), tick)
        return self._record(Intent(
            ActionType.EXPLORE,
            target=f"wander_{self._wander_index}",
            reason="nothing salient; exploring to gather evidence",
            confidence=0.3,
        ), tick)

    def _away_from(self, percept: Percept, position: tuple[float, float]) -> tuple[tuple[float, float], str]:
        """Pick a destination: the furthest known room, else a step backwards.

        Retreating matters more than the precise vector: the door graph is how
        she knows a room exists before she is in it, so fleeing should use it
        rather than reversing into a wall.
        """
        source = percept.spatial
        if self.rooms and source is not None:
            room, point = max(
                self.rooms.items(),
                key=lambda kv: (kv[1][0] - source[0]) ** 2 + (kv[1][1] - source[1]) ** 2,
            )
            return point, f"flee:{room}"
        if source is None:
            return (position[0] * 0.5, position[1] * 0.5), "flee:back"
        dx = position[0] - source[0]
        dy = position[1] - source[1]
        norm = math.hypot(dx, dy) or 1.0
        return (
            min(8.0, max(0.0, position[0] + dx / norm * 3.0)),
            min(8.0, max(0.0, position[1] + dy / norm * 3.0)),
        ), "flee:back"
