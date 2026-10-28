"""Leaf — run Vera headless.

    python -m vera_bishop.leaves.headless --ticks 60
    python -m vera_bishop.leaves.headless --ticks 60 --json report.json

No renderer, no window, no network. This is the way to check that the loop is
alive and what it did.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile

from .. import build
from ..sandbox.world import default_world


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Vera Bishop for a fixed number of ticks.")
    parser.add_argument("--ticks", type=int, default=30)
    parser.add_argument("--home", default=None, help="codex directory (default: a temp dir)")
    parser.add_argument("--json", default=None, help="write the tick report to this path")
    parser.add_argument("--every", type=int, default=1, help="print every Nth tick")
    args = parser.parse_args(argv)

    home = args.home or tempfile.mkdtemp(prefix="vera-headless-")
    # ``build`` is the full assembly: lifecycle, reinforcement, adaptation,
    # contradictions and association all restored from ``home``. A bare
    # VeraLoop would run, but it would be a different, poorer agent.
    vera = build(home, world=default_world())

    reports = []
    for _ in range(max(1, args.ticks)):
        report = vera.tick()
        reports.append(report.to_dict() if hasattr(report, "to_dict") else report)
        if args.every and report.tick % args.every == 0:
            print(report.summary())
            print(f"   saw   {', '.join(report.attention)}")
            print(f"   did   {report.intent.action.value} -> {report.intent.target}")
            print(f"   why   {report.intent.reason}")
            print(f"   mood  {vera.personality.mood}")

    state = vera.state()
    print("\n--- state ---")
    print(json.dumps({k: state[k] for k in ("tick", "body", "affect", "life", "memory_count",
                                           "lifecycle")},
                     indent=2, ensure_ascii=False))
    print(f"\nlifecycle: {len(vera.lifecycle)} records, aged into "
          f"{vera.lifecycle.counts()}")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump({"state": state,
                       "reports": [r if isinstance(r, dict) else r.__dict__ for r in reports]},
                      handle, indent=2, ensure_ascii=False, default=str)
        print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
