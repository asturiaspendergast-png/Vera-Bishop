"""Limbs — arithmetic, done exactly, and then checked.

The reason this file is not three lines of ``eval`` is the same reason the
whole project exists: an answer nobody can check is a guess with good manners.
So every expression is computed **twice, by different arithmetic**:

* the exact path uses :class:`fractions.Fraction`, which is exact for
  ``+ - * /`` on rationals — no rounding happens at all;
* the second path uses :class:`decimal.Decimal` at 50 significant digits,
  which rounds differently and is a separate implementation of division.

If the two disagree beyond a tolerance of 1e-30 relative, the result is an
error, not an answer. That catches an implementation mistake in either path.

For a single binary operation there is a third check, independent of both:
the inverse operation must return the original operand (``a*b = c`` implies
``c/b = a``). Failing it means the algebra is wrong even if the two numeric
paths happen to agree.

What is deliberately not supported: variables (that is algebra, see
``algebra.py``), function calls, and names of any kind. An expression is
arithmetic only if it is made of numbers and operators, so the validator
rejects anything else instead of hoping it is harmless.

Conventions worth knowing:

* ``^`` is read as exponentiation, as a learner means it, not as Python's XOR.
* Unicode ``×``, ``÷``, ``−`` and ``·`` are accepted as ``*``, ``/``, ``-``, ``*``.
* Python's precedence applies, so ``-2**2`` is ``-4``.
* Exponents are capped at 1000 and results at 20,000 bits, so ``9**9**9`` is
  refused rather than allowed to exhaust memory.
"""

from __future__ import annotations

from decimal import Decimal, DivisionByZero, InvalidOperation, localcontext
from fractions import Fraction
import ast
import time

from ...bark.contracts import Provenance, ToolOutcome, ToolStatus, Verification

MAX_EXPONENT = 1000
MAX_BITS = 20_000
DECIMAL_PRECISION = 50
TOLERANCE_EXPONENT = 30

_BIN_OPS = {
    ast.Add: "add",
    ast.Sub: "sub",
    ast.Mult: "mul",
    ast.Div: "div",
    ast.Pow: "pow",
    ast.Mod: "mod",
    ast.FloorDiv: "floordiv",
}

_TRANSLATION = {
    "×": "*",
    "·": "*",
    "÷": "/",
    "−": "-",
    "–": "-",
    "—": "-",
    "²": "**2",
    "³": "**3",
}


class _Refused(Exception):
    """The expression is well formed but outside what this tool will do."""


class _Disagreement(Exception):
    """The two arithmetic paths produced different answers."""


def _normalise(text: str) -> str:
    out = text.strip()
    for source, target in _TRANSLATION.items():
        out = out.replace(source, target)
    out = out.replace("^", "**")
    out = out.rstrip("=?").strip()
    if out.endswith("="):
        out = out[:-1].strip()
    return out


def _parse(text: str) -> ast.Expression:
    return ast.parse(_normalise(text), mode="eval")


def _check_nodes(node: ast.AST) -> str | None:
    """Return a reason the tree is not arithmetic, or None if it is."""
    for child in ast.walk(node):
        if isinstance(child, ast.BinOp):
            if type(child.op) not in _BIN_OPS:
                return f"unsupported operator {type(child.op).__name__}"
        elif isinstance(child, ast.UnaryOp):
            if not isinstance(child.op, (ast.UAdd, ast.USub)):
                return f"unsupported unary operator {type(child.op).__name__}"
        elif isinstance(child, ast.Constant):
            if isinstance(child.value, bool) or not isinstance(child.value, (int, float)):
                return f"unsupported literal {child.value!r}"
        elif isinstance(child, ast.Expression):
            continue
        # ``ast.walk`` yields the operator nodes themselves (ast.Add, ast.USub,
        # ast.Load...) because they are fields of their parent node. They are not
        # operands; the BinOp/UnaryOp branches above already judged the operator
        # type, so these are skipped rather than treated as unknown nodes.
        elif isinstance(child, (ast.operator, ast.unaryop, ast.expr_context)):
            continue
        else:
            return f"not arithmetic: {type(child).__name__} is not a number or operator"
    return None


def validate(text: str) -> tuple[bool, str]:
    """Is *text* a pure arithmetic expression? Returns (ok, reason)."""
    if not text or not text.strip():
        return False, "empty"
    try:
        tree = _parse(text)
    except SyntaxError as exc:
        return False, f"not a well-formed expression ({exc.msg})"
    reason = _check_nodes(tree)
    if reason:
        return False, reason
    if not any(isinstance(node, ast.Constant) for node in ast.walk(tree)):
        return False, "contains no numbers"
    return True, "pure arithmetic"


def _to_fraction(value: int | float) -> Fraction:
    if isinstance(value, int):
        return Fraction(value)
    # Use the decimal the learner typed, not the binary float it became:
    # 0.1 is a tenth, not 3602879701896397/36028797018963968.
    return Fraction(str(value))


def _guard_size(value: Fraction) -> Fraction:
    if value.numerator.bit_length() + value.denominator.bit_length() > MAX_BITS:
        raise _Refused(f"result exceeds {MAX_BITS} bits; refused rather than computed")
    return value


def _exact(node: ast.AST) -> Fraction:
    if isinstance(node, ast.Expression):
        return _exact(node.body)
    if isinstance(node, ast.Constant):
        return _to_fraction(node.value)
    if isinstance(node, ast.UnaryOp):
        operand = _exact(node.operand)
        return _guard_size(operand if isinstance(node.op, ast.UAdd) else -operand)
    if isinstance(node, ast.BinOp):
        left = _exact(node.left)
        right = _exact(node.right)
        op = type(node.op)
        if op is ast.Add:
            return _guard_size(left + right)
        if op is ast.Sub:
            return _guard_size(left - right)
        if op is ast.Mult:
            return _guard_size(left * right)
        if op is ast.Div:
            if right == 0:
                raise _Refused("division by zero")
            return _guard_size(left / right)
        if op is ast.Pow:
            if right.denominator != 1:
                raise _Refused("exponent must be a whole number")
            exponent = right.numerator
            if abs(exponent) > MAX_EXPONENT:
                raise _Refused(f"exponent {exponent} exceeds the cap of {MAX_EXPONENT}")
            if left == 0 and exponent < 0:
                raise _Refused("zero raised to a negative power")
            return _guard_size(left**exponent)
        if op in (ast.Mod, ast.FloorDiv):
            if left.denominator != 1 or right.denominator != 1:
                raise _Refused("modulo and floor division need whole numbers")
            if right == 0:
                raise _Refused("division by zero")
            return Fraction(
                left.numerator % right.numerator
                if op is ast.Mod
                else left.numerator // right.numerator
            )
    raise _Refused(f"cannot evaluate {type(node).__name__}")


def _decimal(node: ast.AST) -> Decimal:
    if isinstance(node, ast.Expression):
        return _decimal(node.body)
    if isinstance(node, ast.Constant):
        return Decimal(str(node.value))
    if isinstance(node, ast.UnaryOp):
        operand = _decimal(node.operand)
        return operand if isinstance(node.op, ast.UAdd) else -operand
    if isinstance(node, ast.BinOp):
        left = _decimal(node.left)
        right = _decimal(node.right)
        op = type(node.op)
        if op is ast.Add:
            return left + right
        if op is ast.Sub:
            return left - right
        if op is ast.Mult:
            return left * right
        if op is ast.Div:
            return left / right
        if op is ast.Pow:
            if right != right.to_integral_value():
                raise _Refused("exponent must be a whole number")
            return left ** int(right)
        if op is ast.Mod:
            return left % right
        if op is ast.FloorDiv:
            return left // right
    raise _Refused(f"cannot evaluate {type(node).__name__}")


def _inverse_check(node: ast.AST, result: Fraction) -> str | None:
    """For a single binary operation, undo it and compare with the operand."""
    body = node.body if isinstance(node, ast.Expression) else node
    if not isinstance(body, ast.BinOp):
        return None
    left = _exact(body.left)
    right = _exact(body.right)
    op = type(body.op)
    try:
        if op is ast.Add:
            ok, label = (result - right == left), "result - right operand == left operand"
        elif op is ast.Sub:
            ok, label = (result + right == left), "result + right operand == left operand"
        elif op is ast.Mult:
            ok = right != 0 and result / right == left
            label = "result / right operand == left operand"
        elif op is ast.Div:
            ok = right != 0 and result * right == left
            label = "result * right operand == left operand"
        else:
            return None
    except ZeroDivisionError:  # pragma: no cover - guarded above
        return None
    return label if ok else f"inverse check failed ({label})"


def _format(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    reduced = value.denominator
    for factor in (2, 5):
        while reduced % factor == 0:
            reduced //= factor
    if reduced == 1:
        with localcontext() as context:
            context.prec = 40
            exact = Decimal(value.numerator) / Decimal(value.denominator)
        text = format(exact, "f").rstrip("0").rstrip(".")
        return text or "0"
    return f"{value.numerator}/{value.denominator} ≈ {float(value):.10g}"


def evaluate(text: str) -> ToolOutcome:
    """Compute a pure arithmetic expression, verified two ways."""
    started = time.perf_counter()

    def refuse(reason: str) -> ToolOutcome:
        return ToolOutcome(
            status=ToolStatus.REFUSED,
            value=None,
            detail=reason,
            provenance=Provenance(
                source="tool:arithmetic",
                method="exact-rationals",
                verification=Verification.UNVERIFIED,
                detail=reason,
                elapsed_ms=(time.perf_counter() - started) * 1000.0,
            ),
        )

    ok, reason = validate(text)
    if not ok:
        return refuse(reason)

    try:
        tree = _parse(text)
        exact = _exact(tree)
    except _Refused as exc:
        return refuse(str(exc))
    except RecursionError:
        return refuse("expression nested too deeply")
    except ZeroDivisionError:
        return refuse("division by zero")

    try:
        with localcontext() as context:
            context.prec = DECIMAL_PRECISION
            approximate = _decimal(tree)
        drift = abs(exact - Fraction(approximate))
    except (DivisionByZero, InvalidOperation, ZeroDivisionError, ValueError) as exc:
        return refuse(f"decimal path failed: {exc}")
    except OverflowError:
        return refuse("decimal path overflowed")

    tolerance = Fraction(1, 10**TOLERANCE_EXPONENT) * max(Fraction(1), abs(exact))
    if drift > tolerance:
        return ToolOutcome(
            status=ToolStatus.ERROR,
            value=None,
            detail=(
                "the two arithmetic paths disagree "
                f"(exact {exact}, decimal {approximate}, drift {float(drift):.3e}); "
                "refusing to report either"
            ),
            provenance=Provenance(
                source="tool:arithmetic",
                method="exact-rationals vs decimal",
                verification=Verification.UNVERIFIED,
                detail=f"drift {float(drift):.3e} exceeded tolerance",
                elapsed_ms=(time.perf_counter() - started) * 1000.0,
            ),
        )

    display = _format(exact)
    inverse = _inverse_check(tree, exact)
    checks = [
        f"exact rationals agree with {DECIMAL_PRECISION}-digit decimal (drift {float(drift):.1e})"
    ]
    if inverse:
        checks.append(inverse)
    if inverse is not None and inverse.startswith("inverse check failed"):
        return ToolOutcome(
            status=ToolStatus.ERROR,
            value=None,
            detail=inverse,
            provenance=Provenance(
                source="tool:arithmetic",
                method="exact-rationals",
                verification=Verification.UNVERIFIED,
                detail=inverse,
                elapsed_ms=(time.perf_counter() - started) * 1000.0,
            ),
        )

    return ToolOutcome(
        status=ToolStatus.OK,
        value=display,
        detail=f"{display} (exact {exact})",
        provenance=Provenance(
            source="tool:arithmetic",
            method="exact-rationals + decimal cross-check",
            verification=Verification.VERIFIED,
            detail="; ".join(checks),
            elapsed_ms=(time.perf_counter() - started) * 1000.0,
        ),
    )
