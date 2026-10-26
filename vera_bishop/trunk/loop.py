"""Trunk — the loop.

This is the file the whole project was missing: one place where perception,
attention, Möbius verification, appraisal, memory, decision and action happen
in a fixed order, once per tick.

Order is the design. Nothing acts before it is appraised; nothing is
remembered before it is perceived; nothing is claimed as verified before it
has been round the strip twice.
"""
from __future__ import annotations

import time
from typing import Any, Iterable

from ..bark.contracts import (
    ActionType, BodyState, Intent, IntentStatus, PerceptSet, SenseName, TickReport,
)
from ..bark.ports import MemoryPort
from ..branches.action.executive import Executive
from ..branches.affect.personality import Personality
from ..branches.cognition.appraisal import appraise
from ..branches.cognition.attention import Attention
from ..branches.cognition.lattice import ThoughtLattice
from ..branches.cognition.mobius import ClaimStatus, MobiusCircuit, threat_circuit
from ..branches.expression.avatar import AvatarController
from ..branches.expression.voice import Voice
from ..branches.learning.reinforcement import Reinforcement
from ..branches.memory.working import WorkingMemory
from ..branches.perception.big_five import BigFive
from ..root.identity import IDENTITY, VeraIdentity
from ..sandbox.world import LifeGrid, World
from .bus import EventBus

THREAT_OBJECTS = {"knife", "shelf_edge", "kettle", "window_frame", "fire", "edge"}


class VeraLoop:
    """One Vera, one world, one tick at a time."""

    def __init__(
        self,
        world: World,
        memory: MemoryPort,
        *,
        identity: VeraIdentity = IDENTITY,
        personality: Personality | None = None,
        senses: Iterable[SenseName] | None = None,
        bus: EventBus | None = None,
        avatar: AvatarController | None = None,
        voice: Voice | None = None,
        executive: Executive | None = None,
        circuit: MobiusCircuit | None = None,
        body: BodyState | None = None,
        percept_writes_per_tick: int = 2,
    ) -> None:
        self.world = world
        self.memory = memory
        self.identity = identity
        self.personality = personality or Personality()
        self.bus = bus or EventBus()
        self.body = body or BodyState(x=1.0, y=1.0, energy=0.85)
        self.world.bind(self.body)

        self.senses = BigFive(world, enabled=senses)
        self.attention = Attention()
        self.executive = executive or Executive(rooms=dict(world.map.rooms))
        self.circuit = circuit or threat_circuit()
        self.avatar = avatar or AvatarController(
            locator=world.locate,
            emit=lambda msg: self.bus.publish("avatar.intent", msg, source="avatar"),
        )
        self.voice = voice or Voice()
        self.working = WorkingMemory()
        self.reinforcement = Reinforcement()
        self.life = LifeGrid()
        # The residual-activation field: what was attended, and what is still
        # pulling. Cheap enough to tick every time, synchronous so a tick stays
        # replayable (see branches/cognition/lattice.py).
        self.lattice = ThoughtLattice()
        self.percept_writes_per_tick = percept_writes_per_tick

        self.tick_count = 0
        self.exposure: dict[str, float] = {}
        self.reports: list[TickReport] = []
        self._previous_evidence: dict[str, bool] | None = None
        self.last_verdict: Any = None

    # ----------------------------------------------------------- habituation
    def _habituate(self, labels: list[str]) -> None:
        """Count exposure, and let old exposure fade so nothing is permanent."""
        for key in list(self.exposure):
            self.exposure[key] *= 0.97
            if self.exposure[key] < 0.01:
                del self.exposure[key]
        for label in set(labels):
            self.exposure[label] = self.exposure.get(label, 0.0) + 1.0

    # ------------------------------------------------------------- evidence
    def _evidence(self, percepts: PerceptSet) -> dict[str, bool]:
        labels = {p.label for p in percepts.percepts}
        sight_labels = {p.label for p in percepts.by_sense(SenseName.SIGHT)}
        touch_sharp = any(p.features.get("sharpness", 0.0) > 0.5 for p in percepts.by_sense(SenseName.TOUCH))
        return {
            "obstacle_seen": bool(sight_labels & THREAT_OBJECTS),
            "contact_sharp": touch_sharp,
            "energy_ok": self.body.energy > 0.25,
            "path_visible": bool(sight_labels) or bool(labels),
            "social_present": any(label.startswith("voice:") for label in labels),
        }

    # ----------------------------------------------------------------- tick
    def tick(self) -> TickReport:
        started = time.perf_counter()
        self.tick_count += 1
        tick = self.tick_count
        notes: list[str] = []

        percepts = self.senses.perceive(tick)
        self.bus.publish("perception", {"count": len(percepts.percepts), "tick": tick}, source="big_five")

        bias = self.personality.bias()
        # What she was still thinking about at the end of the previous tick. Read
        # before this tick seeds the lattice, so the influence always runs
        # backwards (memory of attention) and never forwards (rewarding itself).
        residual = self.lattice.totals()
        offered = self.attention.residual_gains(residual)
        focus = self.attention.select(percepts.percepts, bias, residual=residual)
        self.bus.publish("attention", {"focus": [p.label for p in focus], "rejected": self.attention.last_rejected},
                         source="attention")

        evidence = self._evidence(percepts)
        verdict = self.circuit.verify(evidence, self._previous_evidence)
        self._previous_evidence = evidence
        self.last_verdict = verdict
        self.bus.publish("mobius", {"claim": verdict.claim, "status": verdict.status.value,
                                    "forward": verdict.forward, "reverse": verdict.reverse}, source="mobius")

        appraisal = appraise(
            focus or percepts.percepts,
            body_energy=self.body.energy,
            observer=(self.body.x, self.body.y),
            exposure=self.exposure,
        )
        self._habituate(percepts.labels())
        bias = self.personality.update(appraisal)

        # The life grid absorbs what was attended to: a visible trace of load.
        self.life.absorb([p.label for p in focus])
        life = self.life.step()

        # Residual attention: seed what was attended, diffuse once, and read what
        # is still pulling. The read above already tilted this tick's attention;
        # this half is what the next tick will read. The archived build kept the
        # loop on a thread; here it is ordered, one tick, no timer.
        self.lattice.seed_many((p.label, p.salience) for p in focus)
        self.lattice.tick()
        residual_concept, residual_weight = self.lattice.dominant()
        if residual_concept:
            self.working.hold("residual_thought", residual_concept,
                              weight=min(1.0, residual_weight / 10.0), tick=tick)

        query = (percepts.dominant.label if percepts.dominant else "") or "room"
        hits = self.memory.recall(query, limit=3)

        intent = self.executive.decide(
            tick=tick,
            percepts=percepts,
            attention=focus,
            affect={**bias, "caution": bias["caution"]},
            verdict=verdict,
            body_position=(self.body.x, self.body.y),
            memory_hits=len(hits),
        )
        intent.accept()

        # An accepted SPEAK leaves the executive with an empty text field: the
        # words are not the executive's job. Voice builds them from the percepts
        # that caused the intent, so the frame carries evidence rather than a
        # template. Without this the bridge receives "" and says nothing.
        if intent.action is ActionType.SPEAK:
            intent.parameters = dict(intent.parameters or {})
            intent.parameters["text"] = self.voice.say(
                intent, percepts, appraisal, self.personality.mood
            )

        result = None
        if intent.status is IntentStatus.ACCEPTED:
            result = self.avatar.execute(intent, self.body)
            intent.status = IntentStatus.EXECUTED if result.ok else IntentStatus.FAILED
            self.bus.publish("action", {"intent": intent.to_dict(), "result": result.to_dict()}, source="executive")
            if intent.action in (ActionType.CONSUME, ActionType.TOUCH):
                self.world.apply(intent, self.body)

        predicted = intent.confidence
        actual = 1.0 if (result and result.ok) else 0.0
        lesson = self.reinforcement.observe(intent.action.value, verdict.status.value, predicted, actual)

        writes = 0
        for percept in percepts.top(self.percept_writes_per_tick):
            self.memory.remember_percept(percept)
            writes += 1
        if result is not None and result.detail:
            self.working.hold(f"last_action_{tick}", result.detail, weight=0.6, tick=tick)
            self.memory.remember(
                content=f"action {intent.action.value} on {intent.target!r}: {result.detail}",
                kind="procedural",
                source="executive",
                confidence=0.6,
                verification="direct_observation",
                tags=["action", intent.action.value],
            )
            writes += 1

        if verdict.status is ClaimStatus.CONFLICTED:
            self.memory.remember_contradiction(verdict.claim, verdict.forward, bool(verdict.reverse))
            writes += 1
            notes.append("conflict recorded, not resolved")

        for item in self.working.drain_evicted():
            self.memory.remember(
                content=f"working memory evicted {item.key!r}: {item.value}",
                kind="working",
                source="working_memory",
                confidence=0.4,
                verification="inferred",
                tags=["evicted"],
            )
            writes += 1

        self.body.energy = min(1.0, self.body.energy + 0.002)
        self.body.arousal = 0.6 * self.body.arousal + 0.4 * appraisal["arousal"]
        self.world.advance()

        if any(not p.sense for p in percepts.percepts):  # pragma: no cover - defensive
            notes.append("percept with missing sense dropped")

        report = TickReport(
            tick=tick,
            percepts=percepts,
            attention=[p.label for p in focus],
            intent=intent,
            result=result,
            appraisal=appraisal,
            memory_writes=writes,
            mobius={**verdict.to_dict(), "life": life, "lesson": lesson,
                    "lattice": {"dominant": residual_concept,
                                "weight": residual_weight,
                                "active": self.lattice.active(5),
                                "bias": {"read_tick": tick - 1,
                                         "offered": offered,
                                         "applied": dict(self.attention.last_residual_gains)}}},
            body=self.body,
            notes=notes + [f"skipped:{k}" for k in percepts.skipped],
            elapsed_ms=(time.perf_counter() - started) * 1000.0,
        )
        self.reports.append(report)
        if len(self.reports) > 200:
            self.reports = self.reports[-200:]
        self.bus.publish("tick.complete", {"tick": tick, "summary": report.summary()}, source="loop")
        return report

    # ----------------------------------------------------------------- bulk
    def run(self, ticks: int, *, on_tick=None) -> list[TickReport]:
        out = []
        for _ in range(ticks):
            report = self.tick()
            out.append(report)
            if on_tick:
                on_tick(report)
        return out

    # ---------------------------------------------------------------- state
    def state(self) -> dict[str, Any]:
        return {
            "tick": self.tick_count,
            "identity": self.identity.name,
            "body": self.body.to_dict(),
            "affect": self.personality.to_dict(),
            "working_memory": self.working.snapshot(),
            "life": {"generation": self.life.generation, "alive": len(self.life.cells),
                     "activity": round(self.life.activity, 3)},
            "lattice": {"tick": self.lattice.tick_count,
                        "dominant": self.lattice.dominant()[0],
                        "active": self.lattice.active(5),
                        "bias": dict(self.attention.last_residual_gains)},
            "memory_count": self.memory.count(),
            "reliability": dict(self.reinforcement.reliability),
            "verdict": self.last_verdict.to_dict() if self.last_verdict else None,
        }
