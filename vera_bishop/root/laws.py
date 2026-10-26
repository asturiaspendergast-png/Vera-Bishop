"""Root — the laws the runtime enforces on itself.

These are not documentation. Each one has a corresponding check that a test
exercises. A law that cannot be checked is not a law, it is a wish.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Law:
    code: str
    statement: str
    enforced_by: str


LAWS: tuple[Law, ...] = (
    Law(
        "L1",
        "No percept is fabricated. Every percept carries the phase trace that produced it.",
        "SenseOrgan.perceive attaches phase_trace; tests assert trace is non-empty and ordered.",
    ),
    Law(
        "L2",
        "No action runs without an accepted intent.",
        "Executive emits Intent; only accepted intents reach an actuator (loop.py guard).",
    ),
    Law(
        "L3",
        "An odd number of Möbius traversals never yields a verified claim.",
        "MobiusCircuit.verify requires forward and reverse passes to agree.",
    ),
    Law(
        "L4",
        "Memory writes preserve content verbatim and record provenance.",
        "CodexBridge delegates to veracodex, which stores content unmodified.",
    ),
    Law(
        "L5",
        "Bounded resources stay bounded: working memory, attention, and percept count have caps.",
        "Caps are constructor arguments and are asserted in tests.",
    ),
    Law(
        "L6",
        "Uncertainty is represented, never rounded away to confidence 1.0.",
        "Percept.clamped and affect values are clamped to < 1.0 by the uncertainty guard.",
    ),
    Law(
        "L7",
        "The system runs offline. No branch imports a network client.",
        "tests/test_laws.py scans imports across the package.",
    ),
)


def law_codes() -> tuple[str, ...]:
    return tuple(law.code for law in LAWS)
