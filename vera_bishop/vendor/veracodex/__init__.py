"""Vera Codex — an original, local-first memory engine with a Möbius continuity cycle."""
from .domain import LinkRelation, MemoryKind, Sensitivity, VerificationState
from .mana import ManaBudget, ManaVector
from .service import MemoryService
from .spellbook import Spellbook

__version__ = "0.1.0"

__all__ = [
    "LinkRelation",
    "MemoryKind",
    "Sensitivity",
    "VerificationState",
    "ManaBudget",
    "ManaVector",
    "MemoryService",
    "Spellbook",
]
