"""Vera Bishop — the tree.

    root      who she is, and the laws the runtime enforces
    bark      the contracts and ports that cross every branch
    trunk     lifecycle, event bus, and the perception-action tick
    branches  perception, cognition, memory, affect, learning, expression, action
    limbs     adapters: Godot avatar bridge, terminal, Android host, tools
    leaves    runnable entry points
    sandbox   the world, the map graph and the life grid

Everything below is standard library, with one optional exception: the symbolic
arithmetic tool (``limbs/tools/algebra.py``) uses SymPy when it is installed and
reports ``unavailable`` when it is not. Nothing here calls out to a network.

The ``front`` — router, deterministic tools, one typed workspace — is what sits
in front of a language model. See ``leaves/ask.py``.
"""
from __future__ import annotations

from pathlib import Path

from .bark.contracts import (
    ActionType, ActionResult, BodyState, Intent, IntentStatus, Percept,
    PerceptSet, Provenance, Route, RouteDecision, SenseName, TickReport,
    ToolOutcome, ToolStatus, Verification,
)
from .bark.workspace import Workspace
from .branches.action.executive import Executive
from .branches.action.front import Front
from .branches.action.goals import GoalDerivation, GoalLedger, StandingGoal
from .branches.action.router import Router
from .branches.affect.personality import Personality
from .branches.cognition.association import AssociationMemory
from .branches.cognition.contradiction import ContradictionLog
from .branches.cognition.mobius import ClaimStatus, Gate, GateOp, MobiusCircuit, Verdict, threat_circuit
from .branches.cognition.scaffold import ScaffoldCognition
from .branches.expression.anatomy import Anatomy, Injury, JointType
from .branches.expression.avatar import AvatarController
from .branches.expression.body_store import BodyStore
from .branches.expression.face import AU, Expression, FaceDriver
from .branches.expression.rig import Rig
from .branches.expression.self_image import MOOD_PALETTES
from .branches.expression.self_image import build as self_image_spec
from .branches.expression.voice import Voice
from .branches.learning.adaptation import Adaptation
from .branches.learning.reinforcement import Reinforcement
from .branches.memory.codex_bridge import CodexBridge
from .branches.memory.consolidation import Consolidator, Summary
from .branches.memory.lifecycle import LifeRecord, MemoryLifecycle, Recall, fidelity
from .branches.memory.points import KnownPoint, Objection, PointLedger
from .root.identity import IDENTITY, VeraIdentity
from .root.manifest import TREE, verify
from .sandbox.world import LifeGrid, MapGraph, World, default_world
from .trunk.bus import EventBus
from .trunk.commit import JournalError, JournalReport, TickJournal
from .trunk.kernel import VeraKernel
from .trunk.loop import VeraLoop

def _read_version(default: str = "0.0.0") -> str:
    """Read ``VERSION`` instead of keeping a second literal in step with it.

    A version declared twice disagrees with itself eventually: this file said
    ``1.0.0`` while ``VERSION`` said ``5.2.26``, and the changelog records the
    same drift once before (5.2.17 against 5.2.21). The fallback exists so a
    copy without the file — a bare install, a test fixture — still imports.
    """
    try:
        text = Path(__file__).with_name("VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return default
    return text or default


__version__ = _read_version()

__all__ = [
    "AU", "Anatomy", "Expression", "FaceDriver", "Injury", "JointType", "Rig",
    "ActionType", "ActionResult", "AvatarController", "BodyState", "ClaimStatus",
    "Adaptation", "AssociationMemory", "CodexBridge", "Consolidator", "ContradictionLog", "Summary",
    "EventBus", "Executive", "Gate", "GateOp", "IDENTITY", "Intent",
    "LifeRecord", "MemoryLifecycle", "Recall", "Reinforcement", "fidelity",
    "IntentStatus", "LifeGrid", "MapGraph", "MobiusCircuit", "Percept", "PerceptSet",
    "Personality", "ScaffoldCognition", "SenseName", "TREE", "TickReport", "Verdict",
    "VeraIdentity", "VeraKernel", "VeraLoop", "Voice", "World", "__version__", "build",
    "default_world",
    "threat_circuit", "verify",
    "Front", "Router", "Workspace", "Provenance", "Route", "RouteDecision",
    "ToolOutcome", "ToolStatus", "Verification", "GoalLedger", "StandingGoal",
    "BodyStore", "GoalDerivation", "KnownPoint", "Objection", "PointLedger",
    "JournalError", "JournalReport", "TickJournal",
    "MOOD_PALETTES", "self_image_spec",
]


def build(home: str | None = None, *, world: World | None = None,
          identity: VeraIdentity = IDENTITY, derive_goals: bool = True) -> VeraLoop:
    """Assemble a complete Vera: world, codex, five senses, one loop."""
    world = world or default_world()
    # A crashed tick may have left its journal staged. Replay it before any
    # store is opened, so the whole set starts at the same tick.
    journal = TickJournal(home) if home is not None else None
    if journal is not None:
        journal.recover()
    memory = CodexBridge(home)
    lifecycle = MemoryLifecycle.open(home)
    # The two stores that outlive a process: what she can still recall, and
    # what she has learned about what happens when she acts.
    consolidation = Consolidator.open(home, memory)
    reinforcement = Reinforcement.open(home)
    adaptation = Adaptation.open(home)
    contradictions = ContradictionLog.open_log(home)
    association = AssociationMemory.open(home)
    # Causal lessons are the only scaffold state that outlives the process; a
    # reopened scaffold is bound to the live lattice inside the loop.
    scaffold = ScaffoldCognition.open(home)
    # Standing intentions, with their deadlines, survive a restart too. They
    # start empty: a host seeds up to three, and the loop has none otherwise.
    goals = GoalLedger.open(home)
    # The body's commit point: where she was, what she had left, what was broken.
    # A body that resets on every launch is not a body.
    body_store = BodyStore.open(home)
    # What she has verified where: a point is trusted only while its last flag
    # is true, and a point found empty is an objection rather than a guess.
    points = PointLedger.open(home)
    return VeraLoop(world, memory, identity=identity, lifecycle=lifecycle,
                    consolidation=consolidation, reinforcement=reinforcement,
                    adaptation=adaptation, contradictions=contradictions,
                    association=association, scaffold=scaffold, goals=goals,
                    body_store=body_store, points=points, journal=journal,
                    derive_goals=derive_goals)
