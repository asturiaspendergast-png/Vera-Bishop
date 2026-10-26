"""Limbs — the terminal.

The Stitch shell is a terminal-styled place. This is the cheap, honest version
of her presence there: a fixed-width body read-out plus the tick line. No
curses dependency, so it works in Termux, in a pipe, and in a test.
"""
from __future__ import annotations

import shutil
from typing import Iterable

from ..bark.contracts import TickReport

BAR = "▰"
EMPTY = "▱"


def _bar(value: float, width: int = 14) -> str:
    value = max(0.0, min(1.0, value))
    filled = int(round(value * width))
    return BAR * filled + EMPTY * (width - filled)


def _row(text: str, inner: int) -> str:
    return "│ " + text[:inner].ljust(inner) + " │"


def render_tick(report: TickReport, width: int | None = None) -> str:
    width = max(56, width or shutil.get_terminal_size((78, 24)).columns)
    inner = width - 4
    body = report.body
    feel = report.appraisal

    lines = ["┌─ vera ─ tick %04d %s┐" % (report.tick, "─" * (width - 18))]
    lines.append(_row(
        f"body   x={body.x:5.2f}  y={body.y:5.2f}  facing={body.facing:6.1f}  pose={body.pose}", inner))
    lines.append(_row(
        f"energy {_bar(body.energy)} {body.energy:4.2f}    arousal {_bar(body.arousal, 8)} {body.arousal:4.2f}", inner))
    lines.append(_row(
        f"threat {_bar(feel.get('threat', 0.0))} {feel.get('threat', 0.0):4.2f}    "
        f"novelty {_bar(feel.get('novelty', 0.0), 7)} {feel.get('novelty', 0.0):4.2f}", inner))
    lines.append(_row(f"sees   {', '.join(report.attention)}", inner))

    if report.intent:
        lines.append(_row(f"does   {report.intent.action.value} → {report.intent.target}", inner))
        lines.append(_row(f"why    {report.intent.reason}", inner))
    if report.mobius:
        life = report.mobius.get("life", {})
        lines.append(_row(
            f"möbius {report.mobius.get('status', '?')}   "
            f"life-alive {life.get('alive', 0)}   writes {report.memory_writes}", inner))
    lines.append("└" + "─" * (width - 2) + "┘")
    return "\n".join(lines)


def render_history(reports: Iterable[TickReport], limit: int = 20) -> str:
    return "\n".join(r.summary() for r in list(reports)[-limit:])
