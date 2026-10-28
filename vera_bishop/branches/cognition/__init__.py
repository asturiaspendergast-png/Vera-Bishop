"""Cognition branch — public surface for the recovered numbered modules.

Module 068 was an empty package marker in the recovered source. It now exports
the scaffold explicitly, so a caller can reach every implemented cognition
module through this package (and through :data:`COGNITIVE_MODULES`) instead of
guessing its file path.

Module 069 (``attention``) is the one numbered cognition module that was already
a real implementation in the archive; it is re-exported unchanged.
"""
from __future__ import annotations

from .attention import Attention
from .causal import (
    CausalEvidence,
    CausalGraph,
    CausalModel,
    CausalRelationship,
    CausalStatus,
    EvidencePolarity,
    TemporalRelation,
)
from .cellular_memory import CognitiveCell, CognitiveCellField
from .concepts import Concept, ConceptNetwork
from .hypotheses import Hypothesis, HypothesisSet
from .metacognition import MetaCognition, MetaReview
from .planning import Plan, Planner, PlanStep
from .prediction import Prediction, Predictor
from .reasoning import Inference, Reasoner, Rule, default_rules
from .scaffold import ScaffoldCognition, ScaffoldFrame
from .thought_lattice_adapter import ThoughtLatticeAdapter
from .working_memory import BoundedWorkingMemory, WorkingItem

#: The numbered cognition modules this package owns, in numeric order. 068 is
#: the package itself, 069 is the recovered real attention implementation, and
#: 070–079 are the completed scaffold modules.
COGNITIVE_MODULES: tuple[str, ...] = (
    "cognition",
    "cognition.attention",
    "cognition.causal",
    "cognition.cellular_memory",
    "cognition.concepts",
    "cognition.hypotheses",
    "cognition.metacognition",
    "cognition.planning",
    "cognition.prediction",
    "cognition.reasoning",
    "cognition.thought_lattice_adapter",
    "cognition.working_memory",
)

#: The explicit registration table the wiring test checks. Number -> (module
#: below this package, public names that must be present). 068 is the package
#: surface; 069 is the recovered real attention; 070–079 are the completed
#: scaffold. Keeping the numbers here prevents an orphaned file: a module that
#: is not in this table is not considered wired.
MODULE_EXPORTS: dict[int, tuple[str, tuple[str, ...]]] = {
    68: ("branches.cognition", ("ScaffoldCognition", "COGNITIVE_MODULES")),
    69: ("branches.cognition.attention", ("Attention",)),
    70: ("branches.cognition.causal", ("CausalModel", "CausalGraph")),
    71: ("branches.cognition.cellular_memory", ("CognitiveCellField",)),
    72: ("branches.cognition.concepts", ("ConceptNetwork",)),
    73: ("branches.cognition.hypotheses", ("HypothesisSet",)),
    74: ("branches.cognition.metacognition", ("MetaCognition",)),
    75: ("branches.cognition.planning", ("Planner", "Plan")),
    76: ("branches.cognition.prediction", ("Predictor",)),
    77: ("branches.cognition.reasoning", ("Reasoner", "default_rules")),
    78: ("branches.cognition.thought_lattice_adapter", ("ThoughtLatticeAdapter",)),
    79: ("branches.cognition.working_memory", ("BoundedWorkingMemory",)),
}

__all__ = [
    "Attention",
    "CausalEvidence", "CausalGraph", "CausalModel", "CausalRelationship",
    "CausalStatus", "EvidencePolarity", "TemporalRelation",
    "CognitiveCell", "CognitiveCellField",
    "Concept", "ConceptNetwork",
    "Hypothesis", "HypothesisSet",
    "MetaCognition", "MetaReview",
    "Plan", "Planner", "PlanStep",
    "Prediction", "Predictor",
    "Inference", "Reasoner", "Rule", "default_rules",
    "ScaffoldCognition", "ScaffoldFrame",
    "ThoughtLatticeAdapter",
    "BoundedWorkingMemory", "WorkingItem",
    "COGNITIVE_MODULES",
    "MODULE_EXPORTS",
]
