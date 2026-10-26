"""Limbs — deterministic tools.

A model doing arithmetic is a model used badly: it is slow, it costs energy, and
it is sometimes wrong in a way that reads fluently. These tools exist so that
work which has an exact answer is done exactly, and so that the answer arrives
with a check attached rather than a tone of confidence.

Every tool returns a :class:`~vera_bishop.bark.contracts.ToolOutcome`, which
carries its own provenance. Nothing here calls a network.

The names exported below are verbs, not nouns, on purpose: the modules are also
importable (``tools.arithmetic``, ``tools.units``, ``tools.algebra``,
``tools.curriculum``), and a function called ``arithmetic`` would shadow the
module of the same name.
"""
from __future__ import annotations

from .algebra import available as algebra_available
from .algebra import solve_equation
from .arithmetic import evaluate as evaluate_arithmetic
from .arithmetic import validate as validate_arithmetic
from .curriculum import available as curriculum_available
from .curriculum import lookup as lookup_curriculum
from .units import convert as convert_units
from .units import parse_conversion

__all__ = [
    "algebra_available",
    "convert_units",
    "curriculum_available",
    "evaluate_arithmetic",
    "lookup_curriculum",
    "parse_conversion",
    "solve_equation",
    "validate_arithmetic",
]
