"""Expression — the avatar.

This is the answer to "can she move it". Yes: an accepted MOVE intent becomes
a kinematic step in the world, the body's position changes, and the same
intent is serialised into the message the Godot character controller expects.

The split matters. Vera decides *what* she wants to do. This file decides
*how a body does it*: speed, facing, arrival radius, energy cost. The Godot
project stays a renderer and a rig; it holds no policy.
"""
from __future__ import annotations

import math
import time
from typing import Any, Callable

from ...bark.contracts import ActionType, ActionResult, BodyState, Intent

#: Distance at which a move counts as arrived rather than still travelling.
ARRIVAL_RADIUS = 0.18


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
    ) -> None:
        self.speed = speed
        self.bounds = bounds
        self.locator = locator
        self.energy_cost = energy_cost
        self.emit = emit
        self.trace: list[dict] = []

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
        travel = min(self.speed, distance)
        body.x += dx / distance * travel
        body.y += dy / distance * travel
        body.facing = math.degrees(math.atan2(dy, dx))
        self._clamp_to_bounds(body)
        return math.hypot(target[0] - body.x, target[1] - body.y)

    # ------------------------------------------------------------ protocol
    def protocol_message(self, intent: Intent, body: BodyState) -> dict[str, Any]:
        """The exact frame the Godot bridge consumes."""
        params = intent.parameters or {}
        message: dict[str, Any] = {
            "v": 1,
            "op": intent.action.value,
            "pose": body.pose,
            "x": round(body.x, 3),
            "y": round(body.y, 3),
            "facing": round(body.facing, 3),
            "energy": round(body.energy, 3),
            "reason": intent.reason,
        }
        if intent.action is ActionType.MOVE:
            target = self._resolve_target(intent)
            if target:
                message["tx"], message["ty"] = round(target[0], 3), round(target[1], 3)
                message["speed"] = self.speed
        if intent.action is ActionType.SPEAK:
            message["text"] = params.get("text", "")
        return message

    def _send(self, message: dict) -> None:
        self.trace.append(message)
        if len(self.trace) > 200:
            self.trace = self.trace[-200:]
        if self.emit:
            self.emit(message)

    # --------------------------------------------------------------- acting
    def execute(self, intent: Intent, body: BodyState) -> ActionResult:
        started = time.perf_counter()
        action = intent.action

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
            body.pose = "walk" if not arrived else "idle"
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
            body.pose = "look"
            self._send(self.protocol_message(intent, body))
            return ActionResult(intent.intent_id, True, f"looking at {intent.target or 'surroundings'}",
                                (body.x, body.y), elapsed=time.perf_counter() - started)

        if action in (ActionType.SPEAK, ActionType.TOUCH, ActionType.CONSUME):
            body.pose = {"speak": "talk", "touch": "reach", "consume": "drink"}[action.value]
            self._send(self.protocol_message(intent, body))
            return ActionResult(intent.intent_id, True, f"{action.value} {intent.target}".strip(),
                                (body.x, body.y), elapsed=time.perf_counter() - started)

        body.pose = "idle"
        return ActionResult(intent.intent_id, False, f"unhandled action {action}",
                            (body.x, body.y), elapsed=time.perf_counter() - started)
