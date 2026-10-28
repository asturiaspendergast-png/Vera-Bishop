"""Cognition — the scaffold's shared tick (modules 070–079, wired).

Modules 070–079 were recovered as separate small files. Importing them is not
the same as using them. This module runs one cheap, deterministic pass over the
whole set once per tick and returns a :class:`ScaffoldFrame`; the trunk loop
publishes that frame on ``TickReport.mobius["scaffold"]`` and in ``state()``.

Division of labour:

* **causal** proposes and counts evidence for a ``subject -> outcome`` link, and
  separately for the one link that can *demote* a choice (see below);
* **concepts** co-activates what was attended and spreads one hop;
* **cellular_memory** holds a leaky spatial trace of the attended labels;
* **working_memory** keeps the seven most active labels, on the tick clock;
* **prediction** forecasts her energy one tick ahead;
* **hypotheses** ranks explanations for what happened;
* **metacognition** classifies the leading hypothesis as hold/verify/accept;
* **planning** keeps a two-step intention that advances each tick;
* **reasoning** derives one conclusion from explicit rules;
* **thought_lattice_adapter** reads the residual lattice through one surface.

None of these chooses an action. The executive still does that. There is one
narrow exception, and it is a demotion rather than a choice: a harmful contact
leaves causal evidence ``"<action>:<subject> -> harm"``, and while that link is
strong enough and young enough, :meth:`ScaffoldCognition.suppressions` reports
a bounded ``suppress`` signal for that exact pair. The executive may skip that
candidate, which makes it fall through to the next rule it already had. Itcan never add a candidate, and the signal decays with the tick clock so one bad
touch does not veto an action forever. Unlike the rest of the frame, that
evidence is written to ``causal.json`` after each tick and reopened by
``build()``: the decay clock is the tick clock, so a restart resumes it instead
of resetting it. Everything else in this module remains advisory telemetry.
"""
from __future__ import annotations

import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .causal import CausalModel, CausalRelationship, CausalStatus, EvidencePolarity
from .cellular_memory import CognitiveCellField
from .concepts import ConceptNetwork
from .hypotheses import Hypothesis, HypothesisSet
from .metacognition import MetaCognition, MetaReview
from .planning import Plan, Planner
from .prediction import Prediction, Predictor
from .reasoning import Inference, Reasoner, default_rules
from .thought_lattice_adapter import ThoughtLatticeAdapter
from .working_memory import BoundedWorkingMemory, WorkingItem

#: The effect name used for the one link that can demote a choice. It is a
#: name, not a number: the negative valence is the word ``harm``, while the
#: evidence for the link is ordinary support. That distinction is deliberate —
#: "this action was followed by harm" is a positive claim about a bad event.
HARM_EFFECT = "harm"

#: How long (in ticks, from the last harmful observation) the demotion can
#: apply. Long enough to outlive the executive's 20-tick warning cooldown —
#: otherwise the warning would always arrive first and this channel would be
#: silently irrelevant — and short enough that one mistake is not a life
#: sentence (a single 8 J burn is demoted for 21 ticks, an 18 J burn for 24,
#: a 60 J cut for 29 — all measured from the same arithmetic the tests assert).
SUPPRESSION_WINDOW = 60

#: The advisory strength below which the signal stops demoting. Strength is
#: decayed linearly across the window, so this is also the age at which the
#: link goes quiet: floor/window is the fraction of young life it keeps.
SUPPRESSION_FLOOR = 0.25

#: Minimum evidence for the link itself before it is allowed to demote. One
#: observation is enough, which is the point: a burn teaches. The floors are
#: low because a single confident observation computes to about 0.39 (8 J) to
#: 0.49 (60 J); a higher floor would silently ignore the mildest burn.
SUPPRESSION_MIN_STRENGTH = 0.25
SUPPRESSION_MIN_CONFIDENCE = 0.35

#: The only actions the world can refuse with harm. Movement in this sandbox
#: has no injury path, so suppressing it would be an invented restriction with
#: no evidence behind it.
HARM_ACTIONS = ("touch", "consume")


@dataclass(frozen=True)
class ScaffoldFrame:
    tick: int
    dominant: str | None
    concepts: tuple[tuple[str, float], ...]
    field_total: float
    working: tuple[str, ...]
    plan: str | None
    plan_step: str | None
    prediction: dict[str, Any]
    hypothesis: dict[str, Any] | None
    review: dict[str, Any]
    inference: dict[str, Any]
    causal: dict[str, Any] | None
    lattice: tuple[tuple[str, float], ...]
    suppression: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tick": self.tick,
            "dominant": self.dominant,
            "concepts": [list(item) for item in self.concepts],
            "field_total": self.field_total,
            "working": list(self.working),
            "plan": self.plan,
            "plan_step": self.plan_step,
            "prediction": self.prediction,
            "hypothesis": self.hypothesis,
            "review": self.review,
            "inference": self.inference,
            "causal": self.causal,
            "lattice": [list(item) for item in self.lattice],
            "suppression": self.suppression,
        }


class ScaffoldCognition:
    """One deterministic pass over the recovered cognition scaffold."""

    def __init__(
        self,
        *,
        lattice: Any = None,
        working_capacity: int = 7,
        field_size: int = 16,
        max_concepts: int = 128,
        causal: CausalModel | None = None,
    ) -> None:
        self.concepts = ConceptNetwork(max_concepts=max_concepts)
        self.field = CognitiveCellField(field_size, field_size)
        self.working = BoundedWorkingMemory(working_capacity)
        #: The only part of the scaffold that outlives a process: what she has
        #: learned about what follows what. The field, concepts, working set,
        #: plan and hypotheses are a reading of the current run, not a lesson.
        self.causal = causal if causal is not None else CausalModel()
        self.predictor = Predictor()
        self.hypotheses = HypothesisSet()
        self.metacognition = MetaCognition()
        self.planner = Planner()
        self.reasoner = Reasoner(default_rules())
        self.lattice = ThoughtLatticeAdapter(lattice)
        self._plan: Plan | None = None
        self._last: ScaffoldFrame | None = None
        self._last_tick = 0

    # -- construction / persistence --------------------------------------------
    def bind_lattice(self, lattice: Any) -> None:
        """Attach the loop's live lattice, keeping restored causal knowledge.

        A reopened scaffold is built without a lattice (the loop owns it), so
        the trunk binds its lattice here rather than discarding the restored
        model to construct a new engine.
        """
        self.lattice = ThoughtLatticeAdapter(lattice)

    @classmethod
    def open(cls, home: str | Path | None = None, **kwargs: Any) -> "ScaffoldCognition":
        """A scaffold whose causal evidence survives a restart.

        Everything else is deliberately per-run. Persisting the concept network
        or the plan would make a restart replay an old attention rather than
        look at the room she is in now.
        """
        return cls(causal=CausalModel.open(home), **kwargs)

    def save(self) -> Path | None:
        """Persist the causal model if it has a home; a no-op otherwise."""
        return self.causal.save()

    # -- helpers --------------------------------------------------------------
    def _slot(self, label: str) -> tuple[int, int]:
        """Stable placement: CRC32, not Python's salted ``hash``."""
        value = zlib.crc32(label.encode("utf-8"))
        return value % self.field.width, (value // self.field.width) % self.field.height

    def _normalise(self, labels: Iterable[str]) -> list[str]:
        seen: list[str] = []
        for label in labels:
            text = str(label).strip()
            if text and text not in seen:
                seen.append(text)
        return seen

    @staticmethod
    def _bare(label: str) -> str:
        """``sight:kettle`` and ``kettle`` name the same subject."""
        return str(label).split(":", 1)[-1].strip()

    # -- the one steering channel --------------------------------------------
    def _suppression_for(
        self, action: str, subject: str, tick: int
    ) -> tuple[dict[str, Any] | None, str]:
        """The advisory signal for one candidate, or ``None`` and why not.

        The link must (a) exist, (b) not be refuted, (c) be strong and confident
        enough, and (d) be young enough on the tick clock. Strength decays
        linearly to zero across :data:`SUPPRESSION_WINDOW`; the signal stops
        demoting at :data:`SUPPRESSION_FLOOR`. Nothing here reads a clock or a
        random source.
        """
        action = str(action).strip()
        subject = self._bare(subject)
        if not action or not subject:
            return None, "empty action or subject"
        relationship = self.causal.get(f"{action}:{subject}", HARM_EFFECT)
        if relationship is None:
            return None, "no harmful precedent"
        if relationship.status is CausalStatus.REFUTED:
            return None, "the link is refuted by contrary evidence"
        if (relationship.strength < SUPPRESSION_MIN_STRENGTH
                or relationship.confidence < SUPPRESSION_MIN_CONFIDENCE):
            return None, "the link is not strong or confident enough"
        if relationship.last_timestamp is None:
            return None, "the link carries no dated evidence"
        age = float(tick) - float(relationship.last_timestamp)
        if age < 0.0:
            return None, "the evidence is from the future"
        if age >= SUPPRESSION_WINDOW:
            return None, "the precedent is older than the window"
        strength = relationship.strength * (1.0 - age / SUPPRESSION_WINDOW)
        if strength < SUPPRESSION_FLOOR:
            return None, "the signal has decayed below the floor"
        expires = float(relationship.last_timestamp) + SUPPRESSION_WINDOW
        return {
            "signal": "suppress",
            "action": action,
            "subject": subject,
            "reason": (
                f"causal: {action} on {subject} was followed by harm "
                f"{age:.0f} tick(s) ago "
                f"({relationship.observations} observation(s), "
                f"strength {relationship.strength:.2f}, "
                f"decayed {strength:.2f})"
            ),
            "strength": round(strength, 4),
            "link_strength": round(relationship.strength, 4),
            "confidence": round(relationship.confidence, 4),
            "observations": relationship.observations,
            "age": age,
            "expires_tick": expires,
        }, "ok"

    def suppressions(
        self, tick: int, subjects: Iterable[str]
    ) -> dict[tuple[str, str], dict[str, Any]]:
        """Active demotions for the candidates a tick could offer.

        Bounded by the number of subjects offered: at most
        ``len(HARM_ACTIONS) * len(subjects)`` lookups, and only the candidates
        that actually carry a decayed harmful precedent come back. This is a
        filter over already-valid candidates, never a source of new ones.
        """
        out: dict[tuple[str, str], dict[str, Any]] = {}
        for subject in self._normalise(self._bare(s) for s in subjects):
            for action in HARM_ACTIONS:
                signal, _why = self._suppression_for(action, subject, tick)
                if signal is not None:
                    out[(action, subject)] = signal
        return out

    def suppression_status(self, tick: int | None = None) -> dict[str, Any]:
        """The current demotions, for ``state()``. Bounded by the link table."""
        now = self._last_tick if tick is None else int(tick)
        active: list[dict[str, Any]] = []
        for relationship in self.causal.causes_of(HARM_EFFECT):
            action, _, subject = relationship.cause.partition(":")
            if action in HARM_ACTIONS and subject:
                signal, _why = self._suppression_for(action, subject, now)
                if signal is not None:
                    active.append(signal)
        return {
            "active": active[:16],
            "count": len(active),
            "window": SUPPRESSION_WINDOW,
            "floor": SUPPRESSION_FLOOR,
            "last": self._last.suppression if self._last is not None else None,
        }

    # -- the pass -------------------------------------------------------------
    def observe(
        self,
        tick: int,
        labels: Iterable[str],
        *,
        outcome: str | None = None,
        energy: float = 0.5,
        valence: float = 0.0,
        verdict: Any = None,
        intent: Any = None,
        harm: float = 0.0,
        threat: bool = False,
        suppression: dict[str, Any] | None = None,
    ) -> ScaffoldFrame:
        tick = int(tick)
        self._last_tick = tick
        names = self._normalise(labels)
        dominant = names[0] if names else None

        # Concepts: co-occurrence plus one hop of spreading activation.
        self.concepts.observe(names)
        if dominant:
            self.concepts.activate(dominant, 0.4)
        self.concepts.spread()
        top_concepts = tuple((c.name, c.activation) for c in self.concepts.top(3))

        # Cell field: place what was attended, then diffuse one synchronous step.
        for index, name in enumerate(names):
            x, y = self._slot(name)
            self.field.seed(
                x, y,
                activation=min(0.9, 0.45 + 0.1 * index),
                label=name,
                salience=min(1.0, 1.0 / (index + 1)),
                confidence=0.5,
            )
        self.field.step()

        # Working memory: the seven most active labels, aged on the tick clock.
        for index, name in enumerate(names):
            self.working.note(
                WorkingItem(
                    label=name,
                    salience=1.0 / (index + 1),
                    relevance=0.5,
                    emotional_weight=max(0.0, min(0.2, float(valence) * 0.2)),
                    source="tick",
                    created_at=float(tick),
                ),
                now=tick,
            )
        working_labels = tuple(item.label for item in self.working.top(7, now=tick))

        # Causal evidence: only when the world actually answered an action.
        relationship: CausalRelationship | None = None
        if outcome:
            cause = str(intent.target) if getattr(intent, "target", None) else (dominant or "room")
            relationship = self.causal.observe(
                cause,
                str(outcome),
                polarity=EvidencePolarity.SUPPORTS,
                confidence=0.65 if harm > 0 else 0.5,
                source="tick",
                timestamp=float(tick),
                note=f"harm={harm:.3f}" if harm else "",
            )

        # The one link that may demote a later candidate: the action *and* the
        # subject, not the subject alone. "Touch is dangerous" would make her
        # timorous; "touching this burned me" is usable and specific.
        harm_link: dict[str, Any] | None = None
        if harm > 0 and intent is not None:
            action = getattr(getattr(intent, "action", None), "value", None)
            subject = self._bare(getattr(intent, "target", "") or "")
            if action in HARM_ACTIONS and subject:
                observed = self.causal.observe(
                    f"{action}:{subject}",
                    HARM_EFFECT,
                    polarity=EvidencePolarity.SUPPORTS,
                    confidence=min(0.95, 0.55 + float(harm) / 100.0),
                    source="tick:harm",
                    timestamp=float(tick),
                    note=f"harm={float(harm):.1f} {outcome or ''}".strip(),
                )
                harm_link = observed.to_dict()

        # One-step energy forecast. Observe first so the returned value is the
        # forecast for the *next* tick, not a restatement of this one.
        prediction: Prediction = self.predictor.observe(float(energy))

        # Hypotheses: an event claim, or a presence claim when nothing happened.
        if relationship is not None:
            statement = f"{relationship.cause} -> {relationship.effect}"
        else:
            statement = f"{dominant or 'room'} is present"
        hypothesis = self.hypotheses.add(
            statement,
            confidence=0.55,
            evidence=names[:3],
        )
        hypothesis.support(f"tick:{tick}", weight=0.08)
        leading: Hypothesis | None = self.hypotheses.best()

        review: MetaReview = self.metacognition.review(
            leading.statement if leading else statement,
            leading.confidence if leading else 0.0,
            names,
        )

        # Planning: a short intention, advanced one step per tick.
        if self._plan is None or self._plan.status != "open":
            self._plan = self.planner.build(
                f"attend to {dominant or 'the room'}",
                [f"notice {dominant or 'the room'}", f"understand {dominant or 'the room'}"],
            )
        else:
            self.planner.advance(self._plan)
        plan_goal = self._plan.goal
        plan_step = self._plan.current.name if self._plan.current else None

        # Reasoning: explicit facts, explicit rules, no model call.
        facts: set[str] = set(names)
        facts.add("energy_ok" if float(energy) >= 0.25 else "energy_low")
        if threat:
            facts.add("threat_seen")
        else:
            facts.add("not threat_seen")
        if getattr(getattr(verdict, "status", None), "value", None) == "verified":
            facts.add("verified")
        inference: Inference = self.reasoner.infer(sorted(facts))

        frame = ScaffoldFrame(
            tick=tick,
            dominant=dominant,
            concepts=top_concepts,
            field_total=round(self.field.total_activation, 6),
            working=working_labels,
            plan=plan_goal,
            plan_step=plan_step,
            prediction=prediction.to_dict(),
            hypothesis=leading.to_dict() if leading else None,
            review=review.to_dict(),
            inference=inference.to_dict(),
            causal=relationship.to_dict() if relationship is not None else None,
            lattice=tuple(self.lattice.active(3)),
            suppression=(dict(suppression, harm_link=harm_link)
                         if suppression is not None
                         else ({"demoted": [], "harm_link": harm_link}
                               if harm_link is not None else None)),
        )
        self._last = frame
        return frame

    # -- inspection -----------------------------------------------------------
    def status(self, tick: int | None = None) -> dict[str, Any]:
        """Current state for ``state()``.

        ``tick`` is the loop's clock when it is known, so a reopened engine
        reports demotions against *now* instead of against the last tick this
        process happened to run.
        """
        return {
            "concepts": len(self.concepts),
            "field_cells": len(self.field),
            "field_total": round(self.field.total_activation, 6),
            "working": len(self.working),
            "causal_relationships": len(self.causal.relationships()),
            #: The address this model is written to, or None for a bare loop.
            #: A freshly opened home has an address before it has lessons.
            "causal_store": self.causal.path,
            "hypotheses": len(self.hypotheses),
            "plan": (self._plan.to_dict() if self._plan is not None else None),
            "prediction": self.predictor.predict().to_dict(),
            "suppression": self.suppression_status(tick),
            "last": self._last.to_dict() if self._last is not None else None,
        }

    def reset(self) -> None:
        """Forget the run *and* the causal lessons, keeping the store address.

        The empty model keeps ``path`` so the next save overwrites the old
        lessons. Dropping the path would let a restart resurrect links this
        process just decided to forget.
        """
        self.__init__(
            lattice=self.lattice.lattice,
            working_capacity=self.working.capacity,
            field_size=self.field.width,
            max_concepts=self.concepts.max_concepts,
            causal=CausalModel(path=self.causal.path),
        )
