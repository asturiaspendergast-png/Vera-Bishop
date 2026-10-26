"""Typed failures exposed by the Vera Codex API and CLI."""


class VeraCodexError(Exception):
    """Base class for expected application errors."""


class ValidationError(VeraCodexError):
    pass


class MemoryNotFound(VeraCodexError):
    pass


class SpellNotFound(VeraCodexError):
    pass


class PermissionDenied(VeraCodexError):
    pass


class ManaLimitExceeded(VeraCodexError):
    def __init__(self, violations: list[str]):
        self.violations = violations
        super().__init__("Mana limit exceeded: " + "; ".join(violations))


class ScanLimitExceeded(VeraCodexError):
    pass


class SchemaVersionError(VeraCodexError):
    pass
