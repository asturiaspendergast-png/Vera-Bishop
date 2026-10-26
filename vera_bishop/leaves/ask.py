"""Leaf — ask one thing, and see the whole journey.

    python -m vera_bishop.leaves.ask "12 km/h to m/s"
    python -m vera_bishop.leaves.ask "solve 2x + 3 = 11"
    python -m vera_bishop.leaves.ask --json "which lesson teaches place value"

This is the readable half of the Phase 5 gate: the routing decision, the rule
that made it, the check that verified the answer, and the citation if there is
one. If something is unavailable, it says so instead of answering anyway.
"""
from __future__ import annotations

import argparse
import json
import sys

from ..branches.action.front import Front
from ..bark.contracts import Route, Verification


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Route a request to a tool and report honestly.")
    parser.add_argument("request", nargs="+", help="the question or task")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--decisions-only", action="store_true", help="print routing only")
    args = parser.parse_args(argv)

    request = " ".join(args.request)
    front = Front()
    outcome = front.handle(request)
    decision = front.router.decisions[-1]
    answer = front.workspace.answer()

    if args.json:
        print(
            json.dumps(
                {
                    "request": request,
                    "decision": decision.to_dict(),
                    "outcome": outcome.to_dict(),
                    "answer": answer.to_dict() if answer else None,
                    "workspace": front.workspace.to_dict(),
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0 if outcome.ok else 1

    print(f"asked   {request}")
    print(f"route   {decision.route.value}  (rule: {decision.rule}, {decision.confidence:.0%})")
    print(f"why     {decision.reason}")
    print()

    if args.decisions_only:
        print(front.router.log())
        return 0 if outcome.ok else 1

    mark = {
        Verification.VERIFIED: "verified",
        Verification.UNVERIFIED: "unverified",
        Verification.UNAVAILABLE: "unavailable",
    }[outcome.provenance.verification]

    if outcome.ok:
        print(f"answer  {outcome.detail}")
        print(f"state   {mark}  (method: {outcome.provenance.method})")
        if outcome.provenance.detail:
            print(f"check   {outcome.provenance.detail}")
        for citation in outcome.provenance.citations:
            print(f"cite    {citation}")
    else:
        print(f"no answer  [{outcome.status.value}] {outcome.detail}")
        print(f"state      {mark} (method: {outcome.provenance.method})")

    print()
    print(front.workspace.render())
    return 0 if outcome.ok else 1


if __name__ == "__main__":
    sys.exit(main())
