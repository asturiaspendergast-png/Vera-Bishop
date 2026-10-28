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
from ..branches.action.goals import GoalDerivation, GoalLedger
from ..branches.affect.personality import Personality
from ..branches.cognition.appraisal import appraise
from ..branches.cognition.association import AssociationMemory
from ..branches.cognition.attention import Attention
from ..branches.cognition.contradiction import ContradictionLog
from ..branches.cognition.lattice import ThoughtLattice
from ..branches.cognition.mobius import ClaimStatus, MobiusCircuit, threat_circuit
from ..branches.cognition.scaffold import ScaffoldCognition
from ..branches.expression.avatar import AvatarController
from ..branches.expression.body_store import BodyStore
from ..branches.expression.self_image import build as build_self_image
from ..branches.expression.voice import Voice
from ..branches.learning.adaptation import Adaptation
from ..branches.learning.reinforcement import Reinforcement
from ..branches.memory.consolidation import Consolidator
from ..branches.memory.lifecycle import MemoryLifecycle
from ..branches.memory.points import PointLedger
from ..branches.memory.recollection import Recollection
from ..branches.memory.working import WorkingMemory
from ..branches.perception.big_five import BigFive
from ..root.identity import IDENTITY, VeraIdentity
from ..sandbox.world import LifeGrid, World
from .bus import EventBus
from .commit import TickJournal

THREAT_OBJECTS = {"knife", "shelf_edge", "kettle", "window_frame", "fire", "edge"}

#: The verb a record is written with, per sense. A memory of hearing something
#: and a memory of seeing it are not the same claim, even if they share a label.
SENSE_VERBS = {
    SenseName.SIGHT: "saw",
    SenseName.HEARING: "heard",
    SenseName.TOUCH: "felt",
    SenseName.SCENT: "smelled",
    SenseName.TASTE: "tasted",
}


def _place(point: tuple[float, float] | None) -> str:
    return f"at ({point[0]:.1f}, {point[1]:.1f})" if point else ""


def _bare(label: str) -> str:
    """``bitter:tea`` and ``sight:tea`` both name ``tea``."""
    return str(label).split(":", 1)[-1]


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
        lifecycle: MemoryLifecycle | None = None,
        consolidation: Consolidator | None = None,
        reinforcement: Reinforcement | None = None,
        adaptation: Adaptation | None = None,
        contradictions: ContradictionLog | None = None,
        association: AssociationMemory | None = None,
        scaffold: ScaffoldCognition | None = None,
        goals: GoalLedger | None = None,
        goal_derivation: GoalDerivation | None = None,
        derive_goals: bool = True,
        body_store: BodyStore | None = None,
        points: PointLedger | None = None,
        journal: TickJournal | None = None,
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
        # The body's own record, if a previous process left one. Applied only
        # when the store actually read a file, so a fresh home keeps the
        # defaults above and every existing fresh-home run is unchanged.
        self.body_store = body_store
        if self.body_store is not None:
            self.body_store.restore(self.body, self.avatar.anatomy, self.avatar)
        self.voice = voice or Voice()
        # The lifecycle store gives each experience an age. It is separate from
        # the codex on purpose: the codex keeps what happened, this keeps how
        # much of it is left. A restored store is authoritative about its own
        # clock, so a restart cannot make an old memory young again.
        self.lifecycle = lifecycle if lifecycle is not None else MemoryLifecycle()
        # Consolidation is optional so a bare loop stays bare. When present it
        # projects repeated life records into the Codex; it never edits one.
        self.consolidation = consolidation
        self.working = WorkingMemory()
        # A lesson that is rebuilt every launch is not a lesson. The caller may
        # hand in a store loaded from disk; the loop persists it after each tick.
        self.reinforcement = reinforcement if reinforcement is not None else Reinforcement()
        # The three recovered behaviours that are cheap enough to tick: what
        # she learns to attempt, what she holds open, and what she expects.
        self.adaptation = adaptation
        self.contradictions = contradictions
        self.association = association
        self.life = LifeGrid()
        # The residual-activation field: what was attended, and what is still
        # pulling. Cheap enough to tick every time, synchronous so a tick stays
        # replayable (see branches/cognition/lattice.py).
        self.lattice = ThoughtLattice()
        # The recovered cognition scaffold (070–079), run once per tick. It
        # publishes an advisory frame, and it has one narrow steering channel:
        # a harmful contact leaves causal evidence that lets it ask the
        # executive to skip that exact candidate next time. It cannot add a
        # candidate, and the signal decays on the tick clock. A caller may hand
        # in a scaffold reopened from disk; the live lattice is bound to it so
        # the frame still reads this run's residual activation.
        self.scaffold = scaffold if scaffold is not None else ScaffoldCognition()
        self.scaffold.bind_lattice(self.lattice)
        # The intention ledger: what she is in the middle of doing. Empty by
        # default on purpose — a host seeds up to three goals, or the loop
        # correctly has nothing to pursue. Goals may only look or move.
        self.goals = goals if goals is not None else GoalLedger()
        # Derivation turns consolidation into intentions. On by default: a
        # default life should be driven partly by what she has already learned,
        # not only by what is in front of her. ``derive_goals=False`` restores
        # the purely reactive run for a host that wants the old baseline.
        self.goal_derivation = goal_derivation if goal_derivation is not None else GoalDerivation()
        self.derive_goals = bool(derive_goals)
        # The point ledger: where a thing was, flagged true or false. Trust is
        # exactly the last flag being true; a false point is never walked to.
        self.points = points if points is not None else PointLedger()
        # When a journal is supplied it owns the tick's commit: the stores stop
        # writing themselves and the loop stages all of them in one rename.
        self.journal = journal
        if journal is not None:
            for store in (self.adaptation, self.association, self.contradictions):
                if store is not None:
                    store.autosave = False
        self.percept_writes_per_tick = percept_writes_per_tick

        # A committed tick is a tick that happened, even when the memory write
        # for it was lost in the crash. Adopt the body's clock rather than
        # replaying work the world has already seen.
        if self.body_store is not None and self.body_store.tick > self.lifecycle.tick:
            self.lifecycle.tick = self.body_store.tick
        self.tick_count = self.lifecycle.tick
        #: Labels seen in the last few ticks. Used to ask memory the one question
        #: worth asking: "what was here a moment ago that is not here now?"
        self._recent_labels: list[str] = []
        #: Degraded memories she has already said out loud, as (record id,
        #: level). A record is worth saying once at a given level; after that
        #: the sentence would be a loop rather than a rehearsal. Bounded, so a
        #: long run cannot remember every sentence it ever said.
        self._spoken_memories: set[tuple[str, int]] = set()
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

        # Time passes before anything is perceived, so a memory written this
        # tick is a tick younger than one written last tick. Compression is the
        # only thing that never waits for an occasion.
        compressed = self.lifecycle.pass_tick(tick)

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
        if self.contradictions is not None:
            self.contradictions.observe(verdict, tick)
        self.bus.publish("mobius", {"claim": verdict.claim, "status": verdict.status.value,
                                    "forward": verdict.forward, "reverse": verdict.reverse}, source="mobius")

        appraisal = appraise(
            focus or percepts.percepts,
            body_energy=self.body.energy,
            observer=(self.body.x, self.body.y),
            exposure=self.exposure,
        )
        self._habituate(percepts.labels())
        energy_before = self.body.energy
        bias = self.personality.update(appraisal)
        # The body receives the mood before it is asked to move, so this tick's
        # frame carries this tick's face rather than the previous one's.
        if hasattr(self.avatar, "update_affect"):
            self.avatar.update_affect(bias, dict(self.personality.emotions),
                                      mood=self.personality.mood)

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

        # Ask memory about what she is still thinking about and what has left,
        # not about what is standing in front of her: searching for a visible
        # thing can only return records of a visible thing, which is a mirror,
        # not a memory. Spatial records only, because a memory that cannot say
        # where is not a place to walk back to.
        present = set(percepts.labels())
        # Where things are, and whether the last known point still holds. Only
        # the senses that give a stable point are recorded: a fading voice has
        # a position, but it is not a place she can go back to and check.
        tracked = [p for p in percepts.percepts
                   if p.sense in (SenseName.SIGHT, SenseName.TOUCH, SenseName.TASTE)]
        self.points.observe_percepts(tracked, tick)
        # A true point that is empty underfoot is a falsified point, and it owes
        # an objection. The question is asked of the world's raw transduction,
        # not of this tick's PerceptSet: the organs cap what reaches attention,
        # so a sixth object beside her is missing from the percepts while still
        # very much in the room. Checked before the decision so this tick's
        # candidates already know the place is not trusted.
        raw_present = (self.world.present_labels()
                       if hasattr(self.world, "present_labels") else present)
        falsified = self.points.check((self.body.x, self.body.y), raw_present, tick)
        objection = self.points.pending_objection()
        departed = [label for label in reversed(self._recent_labels) if label not in present]
        candidates = []
        for candidate in ([residual_concept] + departed + [percepts.dominant.label if percepts.dominant else ""]):
            if candidate and candidate not in candidates and candidate not in present:
                candidates.append(candidate)
            if len(candidates) >= 3:
                break
        hits: list[dict] = []
        query = "room"
        for candidate in candidates:
            query = candidate
            hits = self.memory.recall(candidate, limit=4, kind="spatial")
            if hits:
                break
        recollection = Recollection.from_hits(hits)
        # A cue is a remembered point. Only a point whose last known flag is
        # true may be walked to; a cue for a place that lied is dropped, not
        # merely demoted. This is stricter than the Codex: a cue from before
        # the ledger existed is unknown, and unknown is not trusted.
        cues = [cue for cue in recollection.unseen(present)
                if self.points.is_trusted(cue.subject)]

        # Rehearsal: seeing a thing again is a recall of what she remembers
        # about it. The store chooses the thinnest memory whose subject is in
        # front of her, and reading it does two things at once — it slows that
        # memory's decay, and it hands voice something with an age in it.
        rehearsed = None
        rehearsal_cue = None
        thinnest = self.lifecycle.topic(present)
        if thinnest is not None:
            rehearsed = self.lifecycle.recall(thinnest.record_id, tick=self.lifecycle.tick)
            if rehearsed is not None:
                self.working.hold("rehearsed_memory", rehearsed.content, weight=0.5, tick=tick)
                if (rehearsed.level > 0
                        and (rehearsed.record_id, rehearsed.level) not in self._spoken_memories):
                    rehearsal_cue = rehearsed

        known = self.known_subjects()
        associations = self.association.warnings() if self.association is not None else {}
        # The only steering channel: active causal demotions for the candidates
        # this tick could offer. Every percept is offered, not just the
        # attended few, because the executive may reach for something the
        # residual attention did not select. Computed before the decision and
        # used only to skip a candidate the ladder already had.
        scaffold_labels = [_bare(p.label) for p in (focus or percepts.percepts)]
        suppressed = self.scaffold.suppressions(tick, percepts.labels())
        intent = self.executive.decide(
            tick=tick,
            percepts=percepts,
            attention=focus,
            affect={**bias, "caution": bias["caution"]},
            verdict=verdict,
            body_position=(self.body.x, self.body.y),
            memory_hits=len(hits),
            cues=cues,
            rehearsal=rehearsal_cue,
            reliability=self.reinforcement.reliability,
            adaptation=(self.adaptation.values() if self.adaptation is not None else None),
            associations=associations,
            conflicts=(self.contradictions.claims()
                       if self.contradictions is not None else None),
            known=known,
            suppressed=suppressed,
            goals=self.goals,
            remembered=self.points.trusted(),
            objection=objection,
        )
        intent.accept()
        if (intent.action is ActionType.SPEAK and intent.target == "deception"
                and objection is not None):
            # Said once. A second objection for the same falsification would be
            # a loop, not an observation.
            self.points.acknowledge(tick, objection)
        if intent.action is ActionType.SPEAK and intent.target == "memory" and rehearsed is not None:
            if len(self._spoken_memories) >= 512:
                self._spoken_memories.clear()
            self._spoken_memories.add((rehearsed.record_id, rehearsed.level))

        # An accepted SPEAK leaves the executive with an empty text field: the
        # words are not the executive's job. Voice builds them from the percepts
        # that caused the intent, so the frame carries evidence rather than a
        # template. Without this the bridge receives "" and says nothing.
        if intent.action is ActionType.SPEAK:
            intent.parameters = dict(intent.parameters or {})
            intent.parameters["text"] = self.voice.say(
                intent, percepts, appraisal, self.personality.mood,
                memory=rehearsed, objection=objection,
            )

        result = None
        outcome = None
        if intent.status is IntentStatus.ACCEPTED:
            result = self.avatar.execute(intent, self.body)
            intent.status = IntentStatus.EXECUTED if result.ok else IntentStatus.FAILED
            # The world answers only the two actions that leave her body. Its
            # answer is what can hurt: energy, and at most one joint impact.
            outcome = self.world.apply(intent, self.body)
            if outcome is not None:
                if outcome.detail:
                    result.detail = outcome.detail
                self.body.energy = min(1.0, max(0.0, self.body.energy + outcome.energy_delta))
                result.harm = outcome.harm
                if outcome.harm > 0:
                    if outcome.joint and hasattr(self.avatar, "injure"):
                        for injury in self.avatar.injure(outcome.harm, joint=outcome.joint):
                            result.injuries += (injury.describe(),)
                    notes.append(f"hurt: {outcome.kind or 'impact'}"
                                 + (f" on {outcome.joint}" if outcome.joint else ""))
            self.bus.publish("action", {"intent": intent.to_dict(), "result": result.to_dict()}, source="executive")

        predicted = intent.confidence
        # An action that hurt her is not a success, whatever else it achieved.
        actual = 1.0 if (result and result.ok and not result.harm) else 0.0
        lesson = self.reinforcement.observe(intent.action.value, verdict.status.value, predicted, actual)
        # Consequences are learned about the *thing*, not only the action kind:
        # "touch is risky" would make her timorous; "the kettle burns" is usable.
        if result is not None and intent.target and intent.action in (ActionType.TOUCH, ActionType.CONSUME):
            self.reinforcement.observe(intent.action.value, intent.target, predicted, actual)

        # Adaptation reads the same outcome, on the tick's clock. It changes
        # how far she will explore next, not what happened this tick.
        if self.adaptation is not None:
            self.adaptation.observe(
                tick=tick,
                harm=result.harm if result is not None else 0.0,
                ok=bool(result is not None and result.ok),
                novel=intent.action in (ActionType.TOUCH, ActionType.CONSUME),
            )
        # Association is about the subject: only an action that reached out of
        # her body, and only when the world actually answered, makes a link.
        if self.association is not None and outcome is not None and intent.target:
            kind = outcome.kind or ("failed" if result is None or not result.ok else "contact")
            self.association.observe_tick(tick, [_bare(intent.target)], kind)

        # The intention ledger advances on the same clock it was written on.
        # ``pursued`` is only set when the goal actually reached the body, so a
        # rejected or failed intent does not count as progress. Completion and
        # abandonment are decided here, once per tick, rather than in the
        # executive, which only reads what is due.
        self.goals.advance(
            tick,
            position=(self.body.x, self.body.y),
            visible={_bare(p.label): p.spatial for p in percepts.percepts
                     if p.sense is SenseName.SIGHT and p.spatial is not None},
            pursued=((intent.parameters or {}).get("goal")
                     if intent.status is IntentStatus.EXECUTED else None),
            remembered=self.points.trusted(),
            # A goal to a point that just lied is given up now, not at its
            # deadline: walking back to an empty place is not persistence.
            missing={event.subject for event in falsified},
        )

        # The recovered cognition scaffold reads this tick's outcome and writes
        # its frame. Its plan and inference are telemetry; the demotion list is
        # what actually reached the executive, and it is empty when no rule
        # offered a suppressed candidate.
        scaffold_frame = self.scaffold.observe(
            tick,
            scaffold_labels,
            outcome=(outcome.kind if outcome is not None and outcome.kind
                     else ("failed" if result is not None and not result.ok else None)),
            energy=self.body.energy,
            valence=self.personality.valence,
            verdict=verdict,
            intent=intent,
            harm=result.harm if result is not None else 0.0,
            threat=bool(evidence.get("obstacle_seen") or evidence.get("contact_sharp")),
            suppression={
                "offered": len(suppressed),
                "demoted": list(self.executive.last_demotions),
                "chosen": {"action": intent.action.value, "target": intent.target},
            },
        )

        # ------------------------------------------------------- life writing
        # What she attends to and what she does about it become experiences with
        # an age. Two percepts per tick rather than all of them: a memory that
        # records everything equally is an index, not an impression.
        store_tick = self.lifecycle.tick
        experienced: list[tuple[str, str, str, str, float]] = []
        for percept in focus[:2]:
            social = percept.sense is SenseName.HEARING and percept.label.startswith("voice:")
            experienced.append((
                "social" if social else "percept",
                percept.label,
                SENSE_VERBS.get(percept.sense, "noticed"),
                _place(percept.spatial),
                percept.salience,
            ))
        if result is not None and result.detail:
            experienced.append(("action", intent.target or intent.action.value,
                                intent.action.value, result.detail, 0.55))
        if intent.action is ActionType.SPEAK and (intent.parameters or {}).get("text"):
            experienced.append(("utterance", intent.target or "someone", "said",
                                str(intent.parameters["text"]), 0.6))
        if energy_before - self.body.energy > 0.01:
            experienced.append(("injury", "body", "lost energy",
                                f"{energy_before:.2f} to {self.body.energy:.2f}", 0.9))
        for event in falsified:
            experienced.append(("deception", event.subject, "found missing",
                                f"was at ({event.x:.1f}, {event.y:.1f}) "
                                f"since tick {event.was_tick}", 0.85))
        for kind, subject, verb, detail, salience in experienced:
            self.lifecycle.write(kind=kind, subject=subject, verb=verb,
                                 detail=detail, salience=salience, tick=store_tick)
        lifecycle_writes = len(experienced)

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

        # Consolidation reads the life store, not the Codex: the life store is
        # ordered by tick, so a summary can name a window and cite ids without
        # scanning a database whose ordering is not part of its contract.
        consolidation_report = None
        if self.consolidation is not None and self.consolidation.due(tick):
            consolidation_report = self.consolidation.run(
                self.lifecycle, tick,
                # A summary must never outlive the records it cites, so when a
                # journal owns the commit this store writes with everything else.
                persist=not (self.journal is not None and self.journal.enabled()),
            )
            writes += len(consolidation_report.summaries)

        # A consolidated pattern becomes at most one intention for the *next*
        # tick. Deriving here rather than at decision time keeps the executive's
        # rule order untouched: memory proposes on one tick, the ladder acts on
        # the next. Re-deriving every tick from the persisted summaries is also
        # what makes a lost goal write self-healing instead of silent: if the
        # save after the body commit is cut short, the goal is proposed again.
        derived_goal = None
        if self.derive_goals:
            derived_goal = self.goal_derivation.derive(
                self.goals,
                self.consolidation.summaries if self.consolidation is not None else (),
                tick=tick,
                visible={_bare(p.label): p.spatial for p in percepts.percepts
                         if p.sense is SenseName.SIGHT},
                position=(self.body.x, self.body.y),
                remembered=self.points.trusted(),
            )

        self.body.energy = min(1.0, self.body.energy + 0.002)
        self.body.arousal = 0.6 * self.body.arousal + 0.4 * appraisal["arousal"]
        self.world.advance()

        self._recent_labels = (self._recent_labels + percepts.labels())[-24:]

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
                    "memory": {"query": query, "hits": len(hits),
                               "cues": [cue.to_dict() for cue in cues[:4]],
                               "used": intent.target if intent.reason.startswith("memory:") else "",
                               "lifecycle": {
                                   "written": lifecycle_writes,
                                   "compressed": len(compressed),
                                   "rehearsed": rehearsed.to_dict() if rehearsed else None,
                                   "records": len(self.lifecycle),
                                   "levels": self.lifecycle.counts()},
                               "consolidation": {
                                   "stats": (self.consolidation.stats()
                                             if self.consolidation is not None else None),
                                   "last": (consolidation_report.to_dict()
                                            if consolidation_report is not None else None)},
                               },
                    "lattice": {"dominant": residual_concept,
                                "weight": residual_weight,
                                "active": self.lattice.active(5),
                                "bias": {"read_tick": tick - 1,
                                         "offered": offered,
                                         "applied": dict(self.attention.last_residual_gains)}},
                    "adaptation": (self.adaptation.snapshot()
                                   if self.adaptation is not None else None),
                    "contradictions": (self.contradictions.snapshot()
                                       if self.contradictions is not None else None),
                    "association": (self.association.snapshot()
                                    if self.association is not None else None),
                    "scaffold": scaffold_frame.to_dict(),
                    "self_image": {key: value for key, value in build_self_image(
                        self.personality.mood, self.identity).items()
                        if key in ("mood", "palette", "appearance", "signature_motif")},
                    "points": {**self.points.snapshot(),
                               "falsified": [event.to_dict() for event in falsified],
                               "objection": (objection.to_dict()
                                             if objection is not None else None)},
                    "goals": {**self.goals.snapshot(),
                              "derived_now": (derived_goal.to_dict()
                                              if derived_goal is not None else None),
                              "derivation": dict(self.goal_derivation.last)},
                    "known": {"count": len(known), "subjects": sorted(known)[:8]}},
            body=self.body,
            notes=notes + [f"skipped:{k}" for k in percepts.skipped],
            elapsed_ms=(time.perf_counter() - started) * 1000.0,
        )
        self.reports.append(report)
        if len(self.reports) > 200:
            self.reports = self.reports[-200:]
        self.bus.publish("tick.complete", {"tick": tick, "summary": report.summary()}, source="loop")
        # ------------------------------------------------------- commit order
        # The tick's stores are one set, committed by one journal
        # (trunk/commit.py):
        #
        # 1. Stage every store's next content into tick.json and rename it into
        #    place. That single rename is the commit point: after it a crash
        #    cannot lose the tick, and before it the tick did not happen.
        # 2. Apply each store file from the staged text, so a crash halfway
        #    leaves a journal the next build replays.
        # 3. Clear the journal after the last file lands.
        #
        # Causal evidence is still first in the staged set and the body is still
        # the file that defines "the tick happened"; the journal makes the rest
        # land with it instead of after it. A bare loop with no journal keeps the
        # old per-store saves, in the old order.
        if self.journal is not None and self.journal.enabled():
            self.journal.stage(tick, self.store_payloads(tick))
            self.journal.apply()
        else:
            self.scaffold.save()
            if self.body_store is not None:
                self.body_store.commit(self.body, self.avatar.anatomy, tick,
                                       actor_tick=self.avatar.tick)
            if self.lifecycle.path is not None:
                self.lifecycle.save()
            if self.reinforcement.path is not None:
                self.reinforcement.save()
            self.goals.save()
        return report

    def store_payloads(self, tick: int) -> dict[str, dict[str, Any]]:
        """Every persistent store's next content, keyed by the file it lands in.

        These are the same payloads each store's own ``save`` would write, so a
        journal entry and a direct save are byte-identical by construction; the
        format is not duplicated, only the render is shared (``trunk/commit.py``).
        """
        entries: dict[str, dict[str, Any]] = {}
        causal = getattr(self.scaffold, "causal", None)
        if causal is not None and causal.path is not None:
            entries["causal.json"] = causal.to_dict()
        if self.body_store is not None and self.body_store.path is not None:
            entries["body.json"] = self.body_store.to_dict(
                self.body, self.avatar.anatomy, tick, actor_tick=self.avatar.tick)
        if self.lifecycle.path is not None:
            entries["memory_lifecycle.json"] = self.lifecycle.to_dict()
        if self.reinforcement.path is not None:
            entries["reinforcement.json"] = self.reinforcement.snapshot()
        if self.adaptation is not None and self.adaptation.path is not None:
            entries["adaptation.json"] = self.adaptation.to_dict()
        if self.association is not None and self.association.path is not None:
            entries["association.json"] = self.association.to_dict()
        if self.contradictions is not None and self.contradictions.path is not None:
            entries["contradictions.json"] = self.contradictions.to_dict()
        if self.consolidation is not None and self.consolidation.path is not None:
            entries["consolidation.json"] = self.consolidation.to_dict()
        if self.goals.path is not None:
            entries["intentions.json"] = self.goals.to_dict()
        if self.points.path is not None:
            entries["points.json"] = self.points.to_dict()
        return entries

    def known_subjects(self) -> set[str]:
        """Things a consolidated summary has already made familiar.

        Action labels (``warning``, ``room:window``) are memories too, but they
        are not destinations. Only a subject that can stand in front of her is
        allowed to make her stop treating it as new.
        """
        if self.consolidation is None:
            return set()
        skip = {"body", "someone", "memory", "warning", "contradiction"}
        return {
            summary.subject for summary in self.consolidation.summaries
            if summary.subject
            and not summary.subject.startswith("room:")
            and summary.subject not in skip
        }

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
            "self_image": build_self_image(self.personality.mood, self.identity),
            "working_memory": self.working.snapshot(),
            "life": {"generation": self.life.generation, "alive": len(self.life.cells),
                     "activity": round(self.life.activity, 3)},
            "lattice": {"tick": self.lattice.tick_count,
                        "dominant": self.lattice.dominant()[0],
                        "active": self.lattice.active(5),
                        "bias": dict(self.attention.last_residual_gains)},
            "memory_count": self.memory.count(),
            "lifecycle": self.lifecycle.stats(),
            "consolidation": (self.consolidation.stats()
                              if self.consolidation is not None else None),
            "known_subjects": sorted(self.known_subjects()),
            "adaptation": (self.adaptation.snapshot()
                           if self.adaptation is not None else None),
            "contradictions": (self.contradictions.snapshot()
                               if self.contradictions is not None else None),
            "association": (self.association.snapshot()
                            if self.association is not None else None),
            "scaffold": self.scaffold.status(self.tick_count),
            "points": self.points.snapshot(),
            "journal": (self.journal.last.to_dict()
                        if self.journal is not None else None),
            "goals": self.goals.snapshot(),
            "reliability": dict(self.reinforcement.reliability),
            "verdict": self.last_verdict.to_dict() if self.last_verdict else None,
        }
