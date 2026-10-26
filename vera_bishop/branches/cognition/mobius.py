r"""Cognition — Möbius logic.

The strip has one side. Walk the whole way round and you arrive where you
started, mirrored. Walk round twice and you are yourself again.

Made concrete, that gives one provable fact and one useful procedure.

**The provable fact.** Every Boolean operator has exactly one dual,
F\*(x) = ¬F(¬x). AND↔OR, NAND↔NOR, NOT↔NOT — but XOR↔XNOR, not XOR. That
surprised this file once; `tests/test_mobius.py` pins it now. The dual is
generally a *different* gate, which is exactly why one traversal is not
enough. What does hold is that duality is an involution on the operator:
`DUALS[DUALS[op]] == op`. Two traversals return the original gate.

**The useful procedure.** So the forward and return passes ask two different
questions of the same evidence:

* forward — is the claim *supported*? F(evidence now)
* reverse — is it *refuted*? ¬F(¬evidence before)

A claim has to survive both:

* both agree -> VERIFIED
* no prior evidence yet -> PROVISIONAL (she has not been round the strip)
* they disagree -> CONFLICTED, never resolved by picking a winner

A conflict means the claim is either no longer supported or no longer
unrefuted. It is withheld from action and handed to the codex as a
contradiction to review (Laws L3, L4).

This is an engineering model of iterative revalidation. It is not a claim
about topology or about cognition.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Iterable, Sequence

from ...bark.errors import GateError


class GateOp(str, Enum):
    AND = "and"
    OR = "or"
    NOT = "not"
    XOR = "xor"
    XNOR = "xnor"
    IMPLIES = "implies"
    NAND = "nand"
    NOR = "nor"
    THRESHOLD = "threshold"


def _and(values: Sequence[bool], threshold: int | None = None) -> bool:
    return all(values) if values else False


def _or(values: Sequence[bool], threshold: int | None = None) -> bool:
    return any(values) if values else False


def _not(values: Sequence[bool], threshold: int | None = None) -> bool:
    if len(values) != 1:
        raise GateError("NOT takes exactly one operand", context={"arity": len(values)})
    return not values[0]


def _xor(values: Sequence[bool], threshold: int | None = None) -> bool:
    return sum(1 for v in values if v) % 2 == 1


def _xnor(values: Sequence[bool], threshold: int | None = None) -> bool:
    return sum(1 for v in values if v) % 2 == 0


def _implies(values: Sequence[bool], threshold: int | None = None) -> bool:
    if len(values) != 2:
        raise GateError("IMPLIES takes exactly two operands", context={"arity": len(values)})
    antecedent, consequent = values
    return (not antecedent) or consequent


def _nand(values: Sequence[bool], threshold: int | None = None) -> bool:
    return not _and(values)


def _nor(values: Sequence[bool], threshold: int | None = None) -> bool:
    return not _or(values)


def _threshold(values: Sequence[bool], threshold: int | None = None) -> bool:
    need = threshold if threshold is not None else (len(values) + 1) // 2
    return sum(1 for v in values if v) >= need


OPERATORS: dict[GateOp, Callable[[Sequence[bool], int | None], bool]] = {
    GateOp.AND: _and,
    GateOp.OR: _or,
    GateOp.NOT: _not,
    GateOp.XOR: _xor,
    GateOp.XNOR: _xnor,
    GateOp.IMPLIES: _implies,
    GateOp.NAND: _nand,
    GateOp.NOR: _nor,
    GateOp.THRESHOLD: _threshold,
}

#: The dual map. ``DUALS[DUALS[op]] == op`` for every key (tested).
#: IMPLIES and THRESHOLD are absent on purpose: their duals are not in this
#: closed operator set (IMPLIES' dual is "b and not a"), so they are only
#: evaluated through ``evaluate_dual``, which is defined for every gate.
DUALS: dict[GateOp, GateOp] = {
    GateOp.AND: GateOp.OR,
    GateOp.OR: GateOp.AND,
    GateOp.NAND: GateOp.NOR,
    GateOp.NOR: GateOp.NAND,
    GateOp.XOR: GateOp.XNOR,
    GateOp.XNOR: GateOp.XOR,
    GateOp.NOT: GateOp.NOT,
}


@dataclass(frozen=True)
class Gate:
    """One logic gate. Outputs are named so gates can chain."""

    name: str
    op: GateOp
    inputs: tuple[str, ...]
    threshold: int | None = None

    def __post_init__(self) -> None:
        if self.op is GateOp.NOT and len(self.inputs) != 1:
            raise GateError(f"gate {self.name!r}: NOT takes exactly one input")
        if self.op is GateOp.IMPLIES and len(self.inputs) != 2:
            raise GateError(f"gate {self.name!r}: IMPLIES takes exactly two inputs")
        if not self.inputs:
            raise GateError(f"gate {self.name!r} has no inputs")

    @property
    def dual_op(self) -> GateOp | None:
        """The named dual, when it is in this closed operator set."""
        return DUALS.get(self.op)

    def evaluate(self, values: dict[str, bool]) -> bool:
        operands = []
        for key in self.inputs:
            if key not in values:
                raise GateError(
                    f"gate {self.name!r} is missing input {key!r}",
                    context={"gate": self.name, "available": sorted(values)},
                )
            operands.append(bool(values[key]))
        return OPERATORS[self.op](operands, self.threshold)

    def evaluate_dual(self, values: dict[str, bool]) -> bool:
        """F*(x) = ¬F(¬x). Defined for every operator, including IMPLIES."""
        operands = [not bool(values[key]) for key in self.inputs]
        return not OPERATORS[self.op](operands, self.threshold)


class ClaimStatus(str, Enum):
    VERIFIED = "verified"
    PROVISIONAL = "provisional"
    CONFLICTED = "conflicted"


@dataclass
class Verdict:
    claim: str
    forward: bool
    reverse: bool | None
    status: ClaimStatus
    notes: list[str] = field(default_factory=list)
    #: The refutation view: ¬F(¬evidence now). Reported, not used to decide.
    dual: bool | None = None

    def to_dict(self) -> dict:
        return {
            "claim": self.claim,
            "forward": self.forward,
            "reverse": self.reverse,
            "dual": self.dual,
            "status": self.status.value,
            "notes": list(self.notes),
        }


class MobiusCircuit:
    """A named set of gates plus the claim gate whose output matters."""

    def __init__(self, gates: Iterable[Gate], *, claim: str) -> None:
        self.gates = list(gates)
        self.claim = claim
        names = [g.name for g in self.gates]
        if len(set(names)) != len(names):
            raise GateError("duplicate gate names in circuit")
        if claim not in names:
            raise GateError(f"claim gate {claim!r} is not in the circuit")
        self._check_acyclic()

    def _check_acyclic(self) -> None:
        """Gates may read external evidence, but not a gate declared later."""
        producers = {g.name for g in self.gates}
        defined: set[str] = set()
        for gate in self.gates:
            forward_refs = [i for i in gate.inputs if i in producers and i not in defined]
            if forward_refs:
                raise GateError(
                    f"gate {gate.name!r} reads {forward_refs} before they are defined; "
                    "declaration order is evaluation order",
                    context={"gate": gate.name},
                )
            defined.add(gate.name)

    # ------------------------------------------------------------------ pass
    def evaluate(self, evidence: dict[str, bool], *, orientation: str = "forward") -> dict[str, bool]:
        """Evaluate every gate in declaration order. Gates may chain."""
        values = dict(evidence)
        for gate in self.gates:
            if orientation in ("forward", "reverse"):
                values[gate.name] = gate.evaluate(values)
            elif orientation == "dual":
                values[gate.name] = gate.evaluate_dual(values)
            else:
                raise GateError(f"unknown orientation {orientation!r}")
        return values

    def verify(self, evidence_now: dict[str, bool], evidence_before: dict[str, bool] | None) -> Verdict:
        try:
            values = self.evaluate(evidence_now)
            forward = bool(values[self.claim])
            dual = bool(self.evaluate(evidence_now, orientation="dual")[self.claim])
        except GateError as exc:
            return Verdict(self.claim, False, None, ClaimStatus.PROVISIONAL,
                           [f"forward pass unavailable: {exc.message}"], dual=None)

        if evidence_before is None:
            return Verdict(self.claim, forward, None, ClaimStatus.PROVISIONAL,
                           ["first traversal: nothing carried across the twist yet"], dual=dual)
        try:
            reverse = bool(self.evaluate(evidence_before)[self.claim])
        except GateError as exc:
            return Verdict(self.claim, forward, None, ClaimStatus.PROVISIONAL,
                           [f"return pass unavailable: {exc.message}"], dual=dual)

        if reverse == forward:
            return Verdict(self.claim, forward, reverse, ClaimStatus.VERIFIED,
                           ["both traversals agree"], dual=dual)
        return Verdict(self.claim, forward, reverse, ClaimStatus.CONFLICTED,
                       ["world changed under the claim; withheld from action and queued for review"],
                       dual=dual)


# ------------------------------------------------------------------ factory
def gate(name: str, op: str, *inputs: str, threshold: int | None = None) -> Gate:
    return Gate(name=name, op=GateOp(op), inputs=tuple(inputs), threshold=threshold)


def threat_circuit() -> MobiusCircuit:
    """The claim Vera needs before stepping forward: 'the way is safe'."""
    return MobiusCircuit(
        [
            gate("obstacle_near", "or", "obstacle_seen", "contact_sharp"),
            gate("not_obstacle", "not", "obstacle_near"),
            gate("body_ready", "and", "energy_ok", "path_visible"),
            gate("way_is_safe", "and", "body_ready", "not_obstacle"),
        ],
        claim="way_is_safe",
    )
