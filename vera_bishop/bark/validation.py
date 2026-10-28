"""Bark — validation primitives for the values that cross a boundary.

Ported from the archive's ``core/validation.py`` (``V06.08`` ruling R-11's
sibling recommendation: the live tree had no validation module at all). The
functions and their contracts are the archive's; what changed is the raise
target. The archive mixed ``TypeError`` and ``ValueError``; every failure here
is a :class:`~vera_bishop.bark.errors.DataContractError` carrying the offending
name, so a caller catches one family and reads one shape of context.

Deliberately dull: no coercion beyond ``float()`` on a numeric range check, no
logging, no configuration, no imports outside the standard library. A validator
that can itself surprise you is not a validator.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from .errors import DataContractError


def _describe(expected: Any) -> str:
    """Render an expected type, or a tuple of them, for an error message."""
    if isinstance(expected, tuple):
        return " or ".join(getattr(t, "__name__", str(t)) for t in expected)
    return getattr(expected, "__name__", str(expected))


def require_type(value: Any, expected_type: Any, name: str = "value") -> Any:
    """Return *value* if it is an instance of *expected_type*, else raise."""
    if not isinstance(value, expected_type):
        want = _describe(expected_type)
        got = type(value).__name__
        raise DataContractError(
            f"{name} must be {want}; got {got}",
            context={"name": name, "expected": want, "got": got},
        )
    return value


def require_nonempty_string(value: Any, name: str = "value") -> str:
    """Return *value* if it is a string with content after stripping."""
    require_type(value, str, name)
    if not value.strip():
        raise DataContractError(
            f"{name} must not be empty", context={"name": name, "got": repr(value)}
        )
    return value


def validate_range(
    value: float,
    minimum: float | None = None,
    maximum: float | None = None,
    name: str = "value",
) -> float:
    """Return *value* as a float, insisting it is finite and within bounds.

    ``bool`` is rejected even though it is an ``int``: a flag is never a
    measurement, and silently accepting one hides a caller's mistake.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataContractError(
            f"{name} must be numeric",
            context={"name": name, "got": type(value).__name__},
        )
    number = float(value)
    if not math.isfinite(number):
        raise DataContractError(
            f"{name} must be finite", context={"name": name, "got": repr(value)}
        )
    if minimum is not None and number < minimum:
        raise DataContractError(
            f"{name} must be >= {minimum}",
            context={"name": name, "value": number, "minimum": minimum},
        )
    if maximum is not None and number > maximum:
        raise DataContractError(
            f"{name} must be <= {maximum}",
            context={"name": name, "value": number, "maximum": maximum},
        )
    return number


def validate_unit_interval(value: float, name: str = "value") -> float:
    """Return *value* as a float in ``[0.0, 1.0]``."""
    return validate_range(value, 0.0, 1.0, name)


def require_mapping(value: Any, name: str = "value") -> Mapping:
    """Return *value* if it behaves as a mapping."""
    if not isinstance(value, Mapping):
        raise DataContractError(
            f"{name} must be a mapping",
            context={"name": name, "got": type(value).__name__},
        )
    return value


def require_sequence(value: Any, name: str = "value") -> Sequence:
    """Return *value* if it is a sequence that is not a bare string.

    Strings and bytes are sequences, which is exactly why they are excluded:
    passing ``"abc"`` where a list of items is expected must fail loudly.
    """
    if isinstance(value, (str, bytes, bytearray)) or not isinstance(value, Sequence):
        raise DataContractError(
            f"{name} must be a sequence",
            context={"name": name, "got": type(value).__name__},
        )
    return value
