"""Harness — line-numbered logs.

One JSON object per line, appended to ``logs/<script>-<date>.jsonl``. Append-only
and git-ignored, because a log that is committed is a log that gets edited.

Three rules, enforced where they can be and documented where they cannot:

- never log a secret — a record carries a code and a subject, not an environment;
- never log a whole document — ``message`` is truncated at ``MAX_MESSAGE``;
- ``line`` is the source line of the failing check, not of a traceback.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .tags import TAGS, Diagnostic, Tag

MAX_MESSAGE = 300
MAX_CONTEXT_VALUE = 120


def log_dir(root: str | Path | None = None) -> Path:
    """``$VERA_LOGS``, else ``<root>/logs``, else ``./logs``."""
    configured = os.environ.get("VERA_LOGS")
    if configured:
        return Path(configured)
    return Path(root or ".") / "logs"


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def log_path(script: str, *, root: str | Path | None = None) -> Path:
    stem = script.replace(os.sep, "_").removesuffix(".py")
    return log_dir(root) / f"{stem}-{_today()}.jsonl"


def _clip(value: object, limit: int) -> str:
    text = str(value)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def record(
    tag: Tag | str,
    script: str,
    message: str,
    *,
    line: int | None = None,
    subject: str | None = None,
    context: dict | None = None,
    root: str | Path | None = None,
    when: str | None = None,
) -> dict:
    """Append one record and return it. Unknown tags raise: a typo is not a category."""
    code = tag.value if isinstance(tag, Tag) else str(tag)
    if code not in TAGS:
        raise ValueError(f"unknown tag {code!r}; known: {', '.join(TAGS)}")
    entry = {
        "ts": when or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "tag": code,
        "script": script,
        "line": line,
        "subject": subject,
        "message": _clip(message, MAX_MESSAGE),
        "context": {str(key): _clip(value, MAX_CONTEXT_VALUE) for key, value in (context or {}).items()},
    }
    path = log_path(script, root=root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry


def record_diagnostic(diagnostic: Diagnostic, script: str, *, root: str | Path | None = None) -> dict:
    payload = diagnostic.record(script)
    return record(
        payload["tag"],
        script,
        payload["message"],
        line=payload["line"],
        subject=payload["subject"],
        context=payload["context"],
        root=root,
    )


def read(*, root: str | Path | None = None, script: str | None = None) -> list[dict]:
    """Every record for today, oldest first. Unreadable lines are reported, not skipped."""
    path = log_path(script, root=root) if script else None
    paths = [path] if path else sorted(log_dir(root).glob(f"*-{_today()}.jsonl"))
    entries: list[dict] = []
    for candidate in paths:
        if not candidate.exists():
            continue
        for number, line in enumerate(candidate.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                entries.append({"tag": "E-PARSE", "message": f"unreadable record in {candidate.name}:{number}"})
    return entries


def tail(count: int = 10, *, root: str | Path | None = None) -> list[dict]:
    """The last ``count`` records — what a failing run prints so nobody has to open the file."""
    return read(root=root)[-count:]
