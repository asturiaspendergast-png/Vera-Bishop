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
    Node("branch:cognition", "branches.cognition.attention", "bounded selection; nothing unselected can act"),
    Node("branch:cognition", "branches.cognition.appraisal", "what a percept means to her"),
    Node("branch:cognition", "branches.cognition.mobius", "logic gates and two-traversal verification"),
    Node("branch:cognition", "branches.cognition.lattice", "residual activation: what is still being thought about"),
    Node("branch:memory", "branches.memory.codex_bridge", "port onto the vendored Codex engine"),
    Node("branch:memory", "branches.memory.working", "bounded working memory and eviction"),
    Node("branch:affect", "branches.affect.personality", "OCEAN, Plutchik, relationship; asks root for the register"),
    Node("branch:learning", "branches.learning.reinforcement", "prediction error -> reliability"),
    Node("branch:expression", "branches.expression.avatar", "accepted intent -> movement + protocol frame"),
    Node("branch:expression", "branches.expression.voice", "what she says, and what she refuses to claim"),
    Node("branch:action", "branches.action.executive", "the single decision per tick"),
    Node("sandbox", "sandbox.world", "the room, the map graph and the life grid"),
    Node("limbs", "limbs.godot_bridge", "TCP JSON bridge to the ArcaneWardrobeRPG avatar"),
    Node("limbs", "limbs.godot_server", "runs the loop and pushes frames to Godot"),
    Node("limbs", "limbs.terminal", "ANSI body-state view for a terminal session"),
    Node("limbs", "limbs.android", "capability probe for the APK / Termux host"),
    Node("limbs", "limbs.stitchrip", "the `vera` builtin inside the StitchRIP shell"),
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
