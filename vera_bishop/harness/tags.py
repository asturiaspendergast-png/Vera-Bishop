"""Harness — the failure taxonomy. Six tags, not sixty.

A tag that appears once is a message, not a category, so the set is deliberately
small. Every script that can fail names one of these instead of inventing a
sixth way to say "file missing".
"""
from __future__ import annotations

from enum import Enum


class Tag(str, Enum):
    IO = "E-IO"
    PARSE = "E-PARSE"
    CONTRACT = "E-CONTRACT"
    DRIFT = "E-DRIFT"
    ENV = "E-ENV"
    BUDGET = "E-BUDGET"


TAGS: tuple[str, ...] = tuple(tag.value for tag in Tag)

MEANING: dict[str, str] = {
    Tag.IO.value: "a declared file or directory is missing",
    Tag.PARSE.value: "input could not be read",
    Tag.CONTRACT.value: "a validation rule refused the data",
    Tag.DRIFT.value: "a generated artefact no longer matches its source",
    Tag.ENV.value: "a capability is absent",
    Tag.BUDGET.value: "a limit was hit",
}


class Diagnostic(Exception):
    """A failure that knows its tag, its source line and its subject.

    `line` is the line of the check that failed, not a traceback line — a
    traceback tells you where the interpreter gave up, which is rarely where the
    rule lives.
    """

    def __init__(
        self,
        tag: Tag | str,
        message: str,
        *,
        line: int | None = None,
        subject: str | None = None,
        context: dict | None = None,
    ) -> None:
        code = tag.value if isinstance(tag, Tag) else str(tag)
        if code not in TAGS:
            raise ValueError(f"unknown tag {code!r}; known: {', '.join(TAGS)}")
        super().__init__(message)
        self.tag = code
        self.message = message
        self.line = line
        self.subject = subject
        self.context = dict(context or {})

    def record(self, script: str) -> dict:
        """The log record this failure would write. No timestamp: the log adds it."""
        return {
            "tag": self.tag,
            "script": script,
            "line": self.line,
            "subject": self.subject,
            "message": self.message,
            "context": self.context,
        }

    def __str__(self) -> str:
        where = f" line {self.line}" if self.line is not None else ""
        who = f" [{self.subject}]" if self.subject else ""
        return f"{self.tag}{where}{who}: {self.message}"
