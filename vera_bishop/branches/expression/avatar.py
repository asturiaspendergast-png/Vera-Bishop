"""Expression — the avatar.

This is the answer to "can she move it". Yes: an accepted MOVE intent becomes
a kinematic step in the world, the body's position changes, and the same intent
is serialised into a frame that carries the *solved pose* — one rotation per
bone, plus the seven small bones of a face.

The split matters. Vera decides *what* she wants to do. This file decides *how
a body does it*: speed, facing, arrival radius, energy cost, the gait phase, the
face that goes with the action, and which of her joints is allowed to move at
all. The Godot project stays a renderer and a rig; it holds no policy.

Three things now happen between an intent and a frame:

* a **pose program** turns the action into anatomical joint values (walk, talk,
  reach, drink, rest, look, hurt, limp);
* the **anatomy** clamps those values and reports what it refused — a sprained
  knee shortens her stride, a fractured one holds at zero;
* the **face** is derived from her affect, her pain and her own words, so a
  smile is a consequence rather than a costume.

Damage is the only thing here she does not choose. ``injure()`` is what the
world calls when she falls, and it is the only path to a dislocation or a
fracture; her own motor commands cannot tear a joint, they can only be refused.
"""
from __future__ import annotations

import math
import time
from typing import Any, Callable

from ...bark.contracts import ActionType, ActionResult, BodyState, Intent
from ...root.identity import IDENTITY, VeraIdentity
from .anatomy import Anatomy, Injury
from .face import FaceDriver
from .rig import Rig
from .self_image import build as build_self_image

#: Distance at which a move counts as arrived rather than still travelling.
ARRIVAL_RADIUS = 0.18

#: Ticks a dislocated joint stays out before she puts it back herself.
REDUCTION_DELAY = 8


class AvatarController:
    """The actuator that moves Vera's body through the sandbox world."""

    name = "avatar"

    def __init__(
        self,
        *,
        speed: float = 1.35,
        bounds: tuple[float, float, float, float] = (0.0, 0.0, 8.0, 8.0),
        locator: Callable[[str], tuple[float, float] | None] | None = None,
        energy_cost: float = 0.006,
        emit: Callable[[dict], None] | None = None,
        anatomy: Anatomy | None = None,
        identity: VeraIdentity = IDENTITY,
    ) -> None:
        self.speed = speed
        self.bounds = bounds
        self.locator = locator
        self.energy_cost = energy_cost
        self.emit = emit
        self.trace: list[dict] = []

        self.anatomy = anatomy or Anatomy()
        self.rig = Rig(self.anatomy)
        self.face = FaceDriver()
        self.identity = identity
        self.mood = "neutral"
        self.tick = 0
        self.phase = 0.0
        self.affect: dict[str, float] = {}
        self.emotions: dict[str, float] = {}
        self.last_frame: dict[str, Any] = {}

    # ------------------------------------------------------------- state in
    def update_affect(self, bias: dict[str, float], emotions: dict[str, float] | None = None,
                      mood: str | None = None) -> None:
        """The loop hands her mood down once a tick; the body does not invent it."""
        self.affect = dict(bias)
        if emotions is not None:
            self.emotions = dict(emotions)
        if mood:
            self.mood = str(mood)

    # ------------------------------------------------------------- helpers
    def _resolve_target(self, intent: Intent) -> tuple[float, float] | None:
        params = intent.parameters or {}
        if "x" in params and "y" in params:
            return (float(params["x"]), float(params["y"]))
        if self.locator and intent.target:
            return self.locator(intent.target)
        return None

    def _clamp_to_bounds(self, body: BodyState) -> None:
        min_x, min_y, max_x, max_y = self.bounds
        body.x = max(min_x, min(max_x, body.x))
        body.y = max(min_y, min(max_y, body.y))

    def _step_toward(self, body: BodyState, target: tuple[float, float]) -> float:
        dx, dy = target[0] - body.x, target[1] - body.y
        distance = math.hypot(dx, dy)
        if distance <= ARRIVAL_RADIUS:
            return distance
        # Pain slows her down; it does not stop her. A body in pain still walks.
        pace = self.speed * (1.0 - 0.55 * self.anatomy.pain)
        travel = min(pace, distance)
        body.x += dx / distance * travel
        body.y += dy / distance * travel
        body.facing = math.degrees(math.atan2(dy, dx))
        self._clamp_to_bounds(body)
        return math.hypot(target[0] - body.x, target[1] - body.y)

    def _pose_for(self, action: ActionType, arrived: bool = True) -> str:
        """Which motor program the action calls for, damage considered."""
        if action is ActionType.REST:
            return "rest"
        if self.anatomy.pain >= 0.3 and action in (ActionType.MOVE, ActionType.EXPLORE):
            return "limp"
        if self.anatomy.pain >= 0.45 and action is not ActionType.REST:
            return "hurt"
        if action is ActionType.MOVE:
            return "idle" if arrived else "walk"
        if action in (ActionType.LOOK, ActionType.EXPLORE):
            return "look"
        if action is ActionType.SPEAK:
            return "talk"
        if action is ActionType.TOUCH:
            return "reach"
        if action is ActionType.CONSUME:
            return "drink"
        return "idle"

    # ------------------------------------------------------------ protocol
    def protocol_message(self, intent: Intent, body: BodyState) -> dict[str, Any]:
        """The exact frame the Godot bridge consumes, pose already solved."""
        params = intent.parameters or {}
        speaking = str(params.get("text", "")) if intent.action is ActionType.SPEAK else ""
        expression = self.face.express(
            emotions=self.emotions,
            valence=self.affect.get("valence", 0.0),
            energy=self.affect.get("energy", body.energy),
            arousal=body.arousal,
            pain=self.anatomy.pain,
            focus=intent.target or None,
            speaking_text=speaking,
            tick=self.tick,
        )
        solved = self.rig.frame(
            body.pose or self._pose_for(intent.action),
            phase=self.phase,
            expression=expression,
            effort=max(0.0, min(1.0, body.energy)),
        )
        message: dict[str, Any] = {
            "v": 2,
            "op": intent.action.value,
            "pose": solved.pose,
            "x": round(body.x, 3),
            "y": round(body.y, 3),
            "facing": round(body.facing, 3),
            "energy": round(body.energy, 3),
            "pain": round(self.anatomy.pain, 3),
            "reason": intent.reason,
            "expression": expression.describe(),
            "bones": solved.to_dict()["bones"],
            "face": solved.to_dict()["face"],
            "self_image": build_self_image(self.mood, self.identity),
        }
        if intent.action is ActionType.MOVE:
            target = self._resolve_target(intent)
            if target:
                message["tx"], message["ty"] = round(target[0], 3), round(target[1], 3)
                message["speed"] = round(self.speed * (1.0 - 0.55 * self.anatomy.pain), 3)
        if speaking:
            message["text"] = speaking
        self.last_frame = message
        return message

    def _send(self, message: dict) -> None:
        self.trace.append(message)
        if len(self.trace) > 200:
            self.trace = self.trace[-200:]
        if self.emit:
            self.emit(message)

    # --------------------------------------------------------------- damage
    def injure(self, joules: float, *, joint: str | None = None) -> list[Injury]:
        """The world's only way to hurt her. Returns what broke."""
        if joint is not None:
            injury = self.anatomy.impact(joint, joules, tick=self.tick)
            return [injury] if injury else []
        return self.anatomy.fall(joules, tick=self.tick)

    def _heal(self) -> None:
        self.tick += 1
        for injury in self.anatomy.active():
            if injury.severity.value == "dislocation" and self.tick - injury.tick >= REDUCTION_DELAY:
                self.anatomy.reduce(injury.joint, tick=self.tick)
        self.anatomy.advance(self.tick)

    # --------------------------------------------------------------- acting
    def execute(self, intent: Intent, body: BodyState) -> ActionResult:
        started = time.perf_counter()
        action = intent.action
        self._heal()

        if action is ActionType.REST:
            body.pose = "rest"
            body.energy = min(1.0, body.energy + 0.05)
            self._send(self.protocol_message(intent, body))
            return ActionResult(intent.intent_id, True, "resting", (body.x, body.y),
                                elapsed=time.perf_counter() - started)

        if action is ActionType.MOVE:
            target = self._resolve_target(intent)
            if target is None:
                body.pose = "idle"
                return ActionResult(intent.intent_id, False, f"no known location for {intent.target!r}",
                                    (body.x, body.y), elapsed=time.perf_counter() - started)
            remaining = self._step_toward(body, target)
            body.energy = max(0.0, body.energy - self.energy_cost)
            arrived = remaining <= ARRIVAL_RADIUS
            # The gait phase advances with travel, so a slow walk does not moonwalk.
            self.phase += 0.55
            body.pose = self._pose_for(action, arrived)
            self._send(self.protocol_message(intent, body))
            return ActionResult(
                intent.intent_id, True,
                f"moved toward {intent.target or 'point'} ({remaining:.2f} away)",
                (body.x, body.y), arrived=arrived,
                elapsed=time.perf_counter() - started,
            )

        if action in (ActionType.LOOK, ActionType.EXPLORE):
            target = self._resolve_target(intent)
            if target:
                body.facing = math.degrees(math.atan2(target[1] - body.y, target[0] - body.x))
            body.pose = self._pose_for(action)
            self._send(self.protocol_message(intent, body))
            return ActionResult(intent.intent_id, True, f"looking at {intent.target or 'surroundings'}",
                                (body.x, body.y), elapsed=time.perf_counter() - started)

        if action in (ActionType.SPEAK, ActionType.TOUCH, ActionType.CONSUME):
            body.pose = self._pose_for(action)
            self._send(self.protocol_message(intent, body))
            return ActionResult(intent.intent_id, True, f"{action.value} {intent.target}".strip(),
                                (body.x, body.y), elapsed=time.perf_counter() - started)

        body.pose = "idle"
        return ActionResult(intent.intent_id, False, f"unhandled action {action}",
                            (body.x, body.y), elapsed=time.perf_counter() - started)
