"""Permission, input, and resource wards around registered spells."""
from __future__ import annotations

from typing import Any

from .errors import PermissionDenied, ValidationError
from .mana import ManaBudget, ManaVector


class PermissionWard:
    """Require an explicit permission grant before a spell handler runs."""

    @staticmethod
    def authorize(permission: str, grants: set[str], *, spell_name: str) -> None:
        if permission not in grants:
            raise PermissionDenied(
                f"Spell {spell_name!r} requires permission {permission!r}. No operation was performed."
            )


class InputWard:
    """Validate declared required keys before cost estimation or handler execution."""

    @staticmethod
    def validate(required_fields: tuple[str, ...], payload: dict[str, Any], *, spell_name: str) -> None:
        missing = [field for field in required_fields if field not in payload or payload[field] is None]
        if missing:
            raise ValidationError(f"Spell {spell_name!r} requires fields: {', '.join(missing)}.")


class ManaWard:
    """Refuse operations whose preflight estimate exceeds the configured budget."""

    def __init__(self, budget: ManaBudget):
        self.budget = budget

    def admit(self, estimate: ManaVector) -> None:
        self.budget.require(estimate)
