"""Cognition — small explicit plans (module 075).

The recovered 075 returned a single ``PlanStep`` and never advanced it. This
completes the minimum useful planner: a goal, an ordered bounded list of steps,
one current step, explicit completion/abandonment, and persistence.

It is not a planner that invents sub-goals or reasons about the world. The
executive remains the only component allowed to choose an action; this plan is
advisory, and is used here to keep a tick-to-tick intention visible.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

VERSION = 1
STEP_STATUSES = ("pending", "active", "done", "skipped")
PLAN_STATUSES = ("open", "complete", "abandoned")


def _text(value: Any, *, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


@dataclass
class PlanStep:
    name: str
    status: str = "pending"

    def __post_init__(self) -> None:
        self.name = _text(self.name, field_name="step name")
        if self.status not in STEP_STATUSES:
            raise ValueError(f"step status must be one of {STEP_STATUSES}")
        if self.status == "pending":
            self.status = "pending"

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "status": self.status}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PlanStep":
        return cls(name=data["name"], status=data.get("status", "pending"))


@dataclass
class Plan:
    goal: str
    steps: list[PlanStep] = field(default_factory=list)
    status: str = "open"

    def __post_init__(self) -> None:
        self.goal = _text(self.goal, field_name="goal")
        if self.status not in PLAN_STATUSES:
            raise ValueError(f"plan status must be one of {PLAN_STATUSES}")
        if not self.steps:
            self.steps = [PlanStep(name=f"work toward: {self.goal}")]
        if not any(step.status == "pending" for step in self.steps):
            if self.status == "open":
                self.status = "complete"

    @property
    def current(self) -> PlanStep | None:
        for step in self.steps:
            if step.status == "pending":
                return step
        return None

    @property
    def progress(self) -> float:
        done = sum(1 for step in self.steps if step.status in ("done", "skipped"))
        return done / len(self.steps)

    def to_dict(self) -> dict[str, Any]:
        return {
            "goal": self.goal,
            "status": self.status,
            "steps": [step.to_dict() for step in self.steps],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Plan":
        return cls(
            goal=data["goal"],
            steps=[PlanStep.from_dict(step) for step in data.get("steps", [])],
            status=data.get("status", "open"),
        )


class Planner:
    """Build one bounded plan and advance it one step at a time."""

    def __init__(self, *, max_steps: int = 12) -> None:
        if max_steps < 1:
            raise ValueError("max_steps must be >= 1")
        self.max_steps = int(max_steps)

    def build(self, goal: str, steps: Iterable[str] | None = None) -> Plan:
        goal = _text(goal, field_name="goal")
        names = [step for step in (steps or ()) if str(step).strip()]
        if not names:
            names = [f"work toward: {goal}"]
        if len(names) > self.max_steps:
            raise ValueError(f"a plan may have at most {self.max_steps} steps")
        return Plan(goal=goal, steps=[PlanStep(name=str(name)) for name in names])

    def advance(self, plan: Plan, name: str | None = None) -> PlanStep | None:
        """Complete the current step. Re-advancing a complete plan is a no-op."""
        if plan.status != "open":
            return None
        current = plan.current
        if current is None:
            plan.status = "complete"
            return None
        if name is not None and _text(name, field_name="name") != current.name:
            raise ValueError(f"current step is {current.name!r}, not {name!r}")
        current.status = "done"
        if plan.current is None:
            plan.status = "complete"
        return current

    def abandon(self, plan: Plan) -> Plan:
        if plan.status == "open":
            plan.status = "abandoned"
            for step in plan.steps:
                if step.status == "pending":
                    step.status = "skipped"
        return plan


def _selftest() -> None:  # pragma: no cover
    planner = Planner()
    plan = planner.build("find tea", ["look", "walk"])
    planner.advance(plan)
    planner.advance(plan)
    assert plan.status == "complete"


if __name__ == "__main__":  # pragma: no cover
    _selftest()
    print("planning: ok")
