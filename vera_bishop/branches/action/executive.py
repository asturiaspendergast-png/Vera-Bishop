"""Action — the executive.

One place decides what Vera does. Everything upstream contributes evidence;
this file contributes a decision, and it always records why.

The rule order is deliberate and is the part worth reading: survival before
curiosity, curiosity before politeness, and never act on a conflicted claim.
"""
from __future__ import annotations

import math
from typing import Any

from ...bark.contracts import ActionType, Intent, Percept, PerceptSet
from ..cognition.mobius import ClaimStatus, Verdict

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
        self.decisions: list[dict[str, Any]] = []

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
    ) -> Intent:
        energy = affect.get("energy", 1.0)
        caution = affect.get("caution", 0.4)
        curiosity = affect.get("curiosity", 0.5)
        sociability = affect.get("sociability", 0.5)

        # 1. Exhaustion overrides everything else. A tired system lies.
        if energy < 0.2:
            return self._record(Intent(ActionType.REST, reason=f"energy {energy:.2f} below floor",
                                       confidence=0.9), tick)

        # 2. A conflicted claim is not actionable. Look again instead.
        if verdict is not None and verdict.status is ClaimStatus.CONFLICTED:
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

        # 6. Something consumable in reach.
        for percept in percepts.percepts:
            if percept.sense.value == "taste":
                name = percept.label.split(":", 1)[-1]
                return self._record(Intent(
                    ActionType.CONSUME, target=name,
                    reason=f"{name} is present and pleasant enough to take",
                    confidence=0.6,
                ), tick)

        # 7. Nothing pressing: either approach something visible, or explore.
        visible = [p for p in attention if p.sense.value == "sight"]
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
                if curiosity > self.exploration_bias:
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
