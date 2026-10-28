"""Vera Codex — an original, local-first memory engine with a Möbius continuity cycle."""
from .domain import LinkRelation, MemoryKind, Sensitivity, VerificationState
from .mana import ManaBudget, ManaVector
from .service import MemoryService
from .spellbook import Spellbook
from .library import ARTIFACT_SPECS, ArtifactSpec, CodexLibrary, artifact_types
from .evidence_graph import EvidenceGraph, CLAIM_STATUSES
from .retrieval import ConceptExpandedRetriever, LexicalRetriever

__version__ = "0.3.0"

__all__ = [
    "LinkRelation",
    "MemoryKind",
    "Sensitivity",
    "VerificationState",
    "ManaBudget",
    "ManaVector",
    "MemoryService",
    "Spellbook",
    "ARTIFACT_SPECS",
    "ArtifactSpec",
    "CodexLibrary",
    "artifact_types",
    "EvidenceGraph",
    "CLAIM_STATUSES",
    "ConceptExpandedRetriever",
    "LexicalRetriever",
]
