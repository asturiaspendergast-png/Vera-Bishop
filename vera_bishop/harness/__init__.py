"""Harness — the diagnostics toolkit.

Volume 10 specifies five pieces for the "when something goes wrong, tell me the
line and what went wrong" requirement: a tag taxonomy, line-numbered logs,
range/median balancing, redundancy checks and sectional runs. This package is
those five, built rather than described.

Nothing here decides anything. Tags classify, logs record, statistics describe,
redundancy reports — and a report never deletes, rewrites or auto-fixes.
"""
from __future__ import annotations

from .log import record, tail
from .stats import Summary, outliers, summarise
from .tags import TAGS, Diagnostic, Tag

__all__ = [
    "TAGS",
    "Diagnostic",
    "Tag",
    "Summary",
    "summarise",
    "outliers",
    "record",
    "tail",
]
