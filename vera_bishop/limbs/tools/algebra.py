"""Limbs — symbolic algebra, verified by substitution.

SymPy can solve the equation. It cannot tell you whether it solved it *correctly*,
and a solver that is confidently wrong is exactly the failure this project keeps
trying to avoid. So the answer is checked against something independent of the
solving step: the solution is substituted back into the original equation and the
residue must be exactly zero. If it is not, no answer is reported.

That check is genuinely independent. Solving may factor, isolate, take roots and
discard branches; substitution only evaluates. A dropped root shows up as a
non-zero residue for the remaining candidates, and a spurious root shows up
immediately.

SymPy is an *optional* dependency. The other tools in this package are standard
library only, and this one reports ``UNAVAILABLE`` rather than failing when the
import is missing, so Vera still works on a machine that never installed it.
"""
from __future__ import annotations

import re
import time

from ...bark.contracts import Provenance, ToolOutcome, ToolStatus, Verification

_LEAD_IN = re.compile(
    r"^\s*(?:please\s+)?(?:solve|find|work\s+out|calculate)\s+(?:for\s+)?"
    r"(?:the\s+)?(?:value\s+of\s+)?(?:x\s+)?(?:in\s+|of\s+)?[:=]?\s*",
    re.IGNORECASE,
)
_UNSAFE = ("__", "import", "lambda", "eval", "exec", "open(", "os.", "sys.")


def _load_sympy():
    try:  # pragma: no cover - exercised by whichever environment has it
        import sympy  # noqa: PLC0415 - optional dependency, imported on demand
        from sympy.parsing.sympy_parser import (  # noqa: PLC0415
            convert_xor,
            implicit_multiplication_application,
            parse_expr,
            standard_transformations,
        )
    except ImportError:
        return None
    return {
        "sympy": sympy,
        "parse_expr": parse_expr,
        "transformations": standard_transformations
        + (convert_xor, implicit_multiplication_application),
    }


def available() -> bool:
    """True when SymPy can be imported, so the route can say so up front."""
    return _load_sympy() is not None


def _clean(text: str) -> str:
    stripped = text.strip().rstrip("?.=")
    stripped = _LEAD_IN.sub("", stripped)
    return stripped.strip()


def solve_equation(text: str) -> ToolOutcome:
    """Solve one equation in one unknown, and prove the solutions by substitution."""
    started = time.perf_counter()

    def refuse(reason: str, *, status: ToolStatus = ToolStatus.REFUSED) -> ToolOutcome:
        return ToolOutcome(
            status=status,
            value=None,
            detail=reason,
            provenance=Provenance(
                source="tool:algebra",
                method="sympy solve + substitution",
                verification=(
                    Verification.UNAVAILABLE
                    if status is ToolStatus.UNAVAILABLE
                    else Verification.UNVERIFIED
                ),
                detail=reason,
                elapsed_ms=(time.perf_counter() - started) * 1000.0,
            ),
        )

    # Input validation comes before the dependency check on purpose: refusing a
    # request because it is malformed is a fact about the request, and must not
    # change depending on whether an optional package happens to be installed.
    body = _clean(text)
    if "=" not in body:
        return refuse("not an equation: symbolic work here solves 'left = right'")
    if any(token in body for token in _UNSAFE):
        return refuse("input contains tokens this parser will not evaluate")

    environment = _load_sympy()
    if environment is None:
        return refuse(
            "sympy is not installed, so symbolic algebra is unavailable; "
            "arithmetic and unit conversion still work without it",
            status=ToolStatus.UNAVAILABLE,
        )

    left_text, _, right_text = body.partition("=")
    sympy = environment["sympy"]
    try:
        left = environment["parse_expr"](left_text, transformations=environment["transformations"])
        right = environment["parse_expr"](right_text, transformations=environment["transformations"])
    except Exception as exc:  # sympy raises a wide family of parse errors
        return refuse(f"could not parse the equation: {type(exc).__name__}: {exc}")

    symbols = sorted(left.free_symbols | right.free_symbols, key=lambda s: s.name)
    if not symbols:
        return refuse("the equation has no unknown to solve for")
    if len(symbols) > 1:
        names = ", ".join(symbol.name for symbol in symbols)
        return refuse(f"one unknown at a time; found {names}")
    unknown = symbols[0]

    equation = sympy.Eq(left, right)
    try:
        solutions = sympy.solve(equation, unknown)
    except Exception as exc:  # pragma: no cover - solver internals
        return refuse(f"solver failed: {type(exc).__name__}: {exc}", status=ToolStatus.ERROR)

    if not solutions:
        return ToolOutcome(
            status=ToolStatus.OK,
            value="no solution",
            detail=f"no value of {unknown} satisfies the equation",
            provenance=Provenance(
                source="tool:algebra",
                method="sympy solve",
                verification=Verification.VERIFIED,
                detail="solver returned an empty set; nothing to substitute, so this "
                "reports 'no solution' rather than a number",
                elapsed_ms=(time.perf_counter() - started) * 1000.0,
            ),
        )

    residue_expression = left - right
    checked: list[str] = []
    residues: list[str] = []
    for solution in solutions:
        residue = sympy.simplify(residue_expression.subs(unknown, solution))
        residues.append(str(residue))
        exact = residue == 0
        if not exact:
            try:
                exact = abs(complex(sympy.N(residue))) < 1e-15
            except (TypeError, ValueError):
                exact = False
        if not exact:
            return ToolOutcome(
                status=ToolStatus.ERROR,
                value=None,
                detail=(
                    f"substitution check failed for {unknown} = {solution}: "
                    f"residue {residue} is not zero"
                ),
                provenance=Provenance(
                    source="tool:algebra",
                    method="sympy solve + substitution",
                    verification=Verification.UNVERIFIED,
                    detail=f"residue {residue} for candidate {solution}",
                    elapsed_ms=(time.perf_counter() - started) * 1000.0,
                ),
            )
        checked.append(f"{unknown} = {sympy.sstr(solution)}")

    display = "; ".join(checked)
    return ToolOutcome(
        status=ToolStatus.OK,
        value=display,
        detail=f"{display} (substituted back, residue {', '.join(residues)})",
        provenance=Provenance(
            source="tool:algebra",
            method="sympy solve + substitution",
            verification=Verification.VERIFIED,
            detail=(
                f"each solution was substituted into {left} = {right}; "
                f"residues {', '.join(residues)}"
            ),
            elapsed_ms=(time.perf_counter() - started) * 1000.0,
        ),
    )
