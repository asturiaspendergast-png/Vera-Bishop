"""Bark — Vera's error taxonomy, carried over from the original spec tree."""


class VeraError(Exception):
    """Root of every error Vera raises on purpose."""

    def __init__(self, message: str, *, context: dict | None = None):
        super().__init__(message)
        self.message = message
        self.context = context or {}

    def __str__(self) -> str:  # pragma: no cover - trivial
        if self.context:
            return f"{self.message} ({self.context})"
        return self.message


class ConfigurationError(VeraError):
    pass


class DataContractError(VeraError):
    pass


class StateError(VeraError):
    pass


class SenseError(VeraError):
    pass


class MemorySystemError(VeraError):
    pass


class ActuatorError(VeraError):
    pass


class GateError(VeraError):
    """Raised when a Möbius gate is wired with the wrong arity or operand."""
