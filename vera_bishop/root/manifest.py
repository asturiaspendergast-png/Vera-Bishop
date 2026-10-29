"""Root — the manifest.

The tree metaphor is only useful if it is checkable. This module states which
layer every module belongs to, what the layer is for, and then verifies that
the module is present and importable. A missing limb shows up as a failed
manifest, not as a surprise six months later.
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass


@dataclass(frozen=True)
class Node:
    layer: str
    module: str  # full dotted path, without the package name
    purpose: str


TREE: tuple[Node, ...] = (
    Node("root", "root.identity", "who she is; the only layer allowed to state identity"),
    Node("root", "root.brogue", "the register she speaks in: heritage, lexicon, syntax, restraint"),
    Node("root", "root.laws", "the invariants the runtime enforces on itself"),
    Node("root", "root.manifest", "this file; verifies the tree"),
    Node("bark", "bark.contracts", "data every branch exchanges"),
    Node("bark", "bark.ports", "protocols that decouple branches from hardware"),
    Node("bark", "bark.errors", "typed failures"),
    Node("bark", "bark.validation", "typed refusals for values crossing a boundary"),
    Node("bark", "bark.workspace", "the one typed workspace: provenance required, bounded, append-only"),
    Node("bark", "bark.persistence", "one atomic write policy for every JSON store"),
    Node("trunk", "trunk.bus", "synchronous, replayable event bus"),
    Node("trunk", "trunk.kernel", "lifecycle: ordered start, reverse stop, rollback"),
    Node("trunk", "trunk.loop", "the perception-action tick"),
    Node("trunk", "trunk.bridge", "bridge trace contract v0: one verb, one auditable crossing"),
    Node("branch:perception", "branches.perception.organ", "the four-phase sense pipeline"),
    Node("branch:perception", "branches.perception.sight", "modality: sight"),
    Node("branch:perception", "branches.perception.hearing", "modality: hearing"),
    Node("branch:perception", "branches.perception.touch", "modality: touch"),
    Node("branch:perception", "branches.perception.scent", "modality: scent"),
    Node("branch:perception", "branches.perception.taste", "modality: taste"),
    Node("branch:perception", "branches.perception.big_five", "fusion of the five, per-sense isolation"),
    Node("branch:cognition", "branches.cognition", "the cognition package surface (068) and its numbered modules"),
    Node("branch:cognition", "branches.cognition.attention", "bounded selection; nothing unselected can act (069)"),
    Node("branch:cognition", "branches.cognition.causal", "bounded, evidence-counted causal proposals (070)"),
    Node("branch:cognition", "branches.cognition.cellular_memory", "local-interaction activation field (071)"),
    Node("branch:cognition", "branches.cognition.concepts", "concept activation and associative spread (072)"),
    Node("branch:cognition", "branches.cognition.hypotheses", "ranked, evidence-bearing explanations (073)"),
    Node("branch:cognition", "branches.cognition.metacognition", "hold/verify/accept/reject review policy (074)"),
    Node("branch:cognition", "branches.cognition.planning", "bounded plans advanced one step at a time (075)"),
    Node("branch:cognition", "branches.cognition.prediction", "deterministic one-step scalar forecast (076)"),
    Node("branch:cognition", "branches.cognition.reasoning", "explicit forward-chaining rules (077)"),
    Node("branch:cognition", "branches.cognition.thought_lattice_adapter", "one adapter between recovered and live lattice names (078)"),
    Node("branch:cognition", "branches.cognition.working_memory", "tick-clocked bounded working memory (079)"),
    Node("branch:cognition", "branches.cognition.scaffold", "one deterministic pass over 070-079, published by the loop"),
    Node("branch:cognition", "branches.cognition.appraisal", "what a percept means to her"),
    Node("branch:cognition", "branches.cognition.mobius", "logic gates and two-traversal verification"),
    Node("branch:cognition", "branches.cognition.lattice", "residual activation: what is still being thought about"),
    Node("branch:cognition", "branches.cognition.contradiction", "claims held open until the traversals agree twice"),
    Node("branch:cognition", "branches.cognition.association", "subject -> outcome links used for warnings"),
    Node("branch:memory", "branches.memory.codex_bridge", "port onto the vendored Codex engine"),
    Node("branch:memory", "branches.memory.working", "bounded working memory and eviction"),
    Node("branch:memory", "branches.memory.lifecycle", "decay, compression, rehearsal and force-recall"),
    Node("branch:memory", "branches.memory.consolidation", "repetition becomes one semantic claim with evidence ids"),
    Node("branch:affect", "branches.affect.personality", "OCEAN, Plutchik, relationship; asks root for the register"),
    Node("branch:learning", "branches.learning.reinforcement", "prediction error -> reliability"),
    Node("branch:learning", "branches.learning.adaptation", "bounded exploration adapted by harm and success"),
    Node("branch:expression", "branches.expression.avatar", "accepted intent -> movement + solved frame"),
    Node("branch:expression", "branches.expression.self_image", "appearance spec from identity and mood, carried in the frame"),
    Node("branch:expression", "branches.expression.anatomy", "joint kinds, ranges, dislocation, fracture, healing"),
    Node("branch:expression", "branches.expression.face", "action units from affect, pain and speech"),
    Node("branch:expression", "branches.expression.rig", "her joints -> the wardrobe bones, channel by channel"),
    Node("branch:expression", "branches.expression.voice", "what she says, and what she refuses to claim"),
    Node("branch:action", "branches.action.executive", "the single decision per tick"),
    Node("branch:action", "branches.action.goals", "standing intentions: up to three, persisted, with deadlines"),
    Node("sandbox", "sandbox.world", "the room, the map graph and the life grid"),
    Node("limbs", "limbs.godot_bridge", "TCP JSON bridge to the ArcaneWardrobeRPG avatar"),
    Node("limbs", "limbs.godot_server", "runs the loop and pushes frames to Godot"),
    Node("limbs", "limbs.terminal", "ANSI body-state view for a terminal session"),
    Node("limbs", "limbs.android", "capability probe for the APK / Termux host"),
    Node("limbs", "limbs.android_host", "vera-host/1 client: loopback reads of one storage root"),
    Node("limbs", "limbs.stitchrip", "the `vera` builtin inside the StitchRIP shell"),
    Node("harness", "harness.tags", "six failure tags, and the diagnostic that carries one"),
    Node("harness", "harness.log", "line-numbered JSONL logs: append-only, git-ignored, tailed on failure"),
    Node("harness", "harness.stats", "range, median and a balance band for any metric a probe emits"),
    Node("harness", "harness.redundancy", "byte and structure duplicates, reported and never deleted"),
    Node("harness", "harness.sectional", "run one branch, volume or track instead of everything"),
)


def verify(package: str = "vera_bishop") -> dict:
    """Import every node. Returns a report; never raises."""
    broken: list[str] = []
    for node in TREE:
        dotted = f"{package}.{node.module}"
        try:
            importlib.import_module(dotted)
        except Exception as exc:
            broken.append(f"{dotted}: {type(exc).__name__}: {exc}")
    return {
        "nodes": len(TREE),
        "layers": sorted({n.layer for n in TREE}),
        "broken": broken,
        "ok": not broken,
    }


def by_layer() -> dict[str, list[str]]:
    layers: dict[str, list[str]] = {}
    for node in TREE:
        layers.setdefault(node.layer, []).append(node.module)
    return layers
