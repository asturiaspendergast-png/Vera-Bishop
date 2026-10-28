"""Tools — show the three recovered behaviours working in the tick.

This is the command behind the claims in 5.2.8. It runs a normal loop, forces a
Möbius disagreement through the real tick, and restarts from the same home so
the persisted values can be compared rather than asserted.

Usage:
    python -m vera_bishop.tools.wiring_probe
    python -m vera_bishop.tools.wiring_probe --ticks 50 --json
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from collections import Counter

from vera_bishop import build
from vera_bishop.bark.contracts import ActionType
from vera_bishop.branches.cognition.mobius import MobiusCircuit, gate
from vera_bishop.sandbox.world import default_world


def _warnings(reports) -> list[dict]:
    return [
        {"tick": report.tick,
         "text": report.intent.parameters.get("text", ""),
         "reason": report.intent.reason}
        for report in reports
        if report.intent.action is ActionType.SPEAK and report.intent.target == "warning"
    ]


def _refusals(reports) -> list[dict]:
    return [
        {"tick": report.tick,
         "text": report.intent.parameters.get("text", "")}
        for report in reports
        if report.intent.action is ActionType.SPEAK and report.intent.target == "contradiction"
    ]


def normal_and_restart(ticks: int) -> dict:
    home = tempfile.mkdtemp(prefix="vera-wiring-")
    try:
        vera = build(home, world=default_world())
        start = vera.adaptation.values()
        reports = [vera.tick() for _ in range(max(1, ticks))]
        actions = Counter(report.intent.action.value for report in reports)
        first = {
            "ticks": ticks,
            "adaptation_start": start,
            "adaptation_end": vera.adaptation.values(),
            "adaptation_updates": vera.adaptation.parameters["exploration"].updates,
            "actions": dict(sorted(actions.items())),
            "association_links": len(vera.association),
            "warnings_map": vera.association.warnings(),
            "warnings": _warnings(reports),
            "contradictions": vera.contradictions.snapshot(),
            "summaries": len(vera.consolidation),
            "known": sorted(vera.known_subjects()),
            "knowing_tick": next((report.tick for report in reports
                                  if report.mobius["known"]["count"]), None),
            "reliability": {"consume@tea": round(vera.reinforcement.estimate("consume", "tea"), 4),
                            "touch@knife": round(vera.reinforcement.estimate("touch", "knife"), 4)},
        }

        second = build(home, world=default_world())
        restored = {
            "adaptation": second.adaptation.values(),
            "association_observations": second.association.observations,
            "warnings_map": second.association.warnings(),
            "open_conflicts": second.contradictions.snapshot()["open"],
            "summaries": len(second.consolidation),
            "known": sorted(second.known_subjects()),
            "consume@tea": round(second.reinforcement.estimate("consume", "tea"), 4),
        }
        after = [second.tick() for _ in range(8)]
        # The restart half is not only "the file loaded": the restored engines
        # must still move on their own clock. These are read after the ticks.
        restored["adaptation_after_ticks"] = second.adaptation.values()
        restored["association_observations_after_ticks"] = second.association.observations
        restored["tick_after_restart"] = second.tick_count
        restored["warnings"] = _warnings(after)
        restored["consume_attempts"] = sum(
            1 for report in after if report.intent.action is ActionType.CONSUME)
        return {"normal": first, "restart": restored}
    finally:
        shutil.rmtree(home, ignore_errors=True)


def conflict_scenario() -> dict:
    home = tempfile.mkdtemp(prefix="vera-conflict-probe-")
    try:
        vera = build(home, world=default_world())
        vera.circuit = MobiusCircuit(
            [gate("clear", "and", "energy_ok", "path_visible")], claim="clear")
        reports = [vera.tick()]
        for _ in range(3):
            vera.body.energy = 0.10
            reports.append(vera.tick())
        return {
            "steps": [
                {
                    "tick": report.tick,
                    "status": report.mobius["status"],
                    "action": report.intent.action.value,
                    "target": report.intent.target,
                    "text": report.intent.parameters.get("text", ""),
                    "open": report.mobius["contradictions"]["open"],
                    "closed": report.mobius["contradictions"]["closed"],
                }
                for report in reports
            ],
            "refusals": _refusals(reports),
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def summarise(report: dict, out=sys.stdout) -> None:
    normal = report["normal"]
    print(f"normal run            {normal['ticks']} ticks", file=out)
    print(f"adaptation            {normal['adaptation_start']['exploration']} -> "
          f"{normal['adaptation_end']['exploration']} "
          f"({normal['adaptation_updates']} updates)", file=out)
    print(f"actions               {normal['actions']}", file=out)
    print(f"association links     {normal['association_links']} "
          f"{normal['warnings_map']}", file=out)
    print(f"warnings              {len(normal['warnings'])}", file=out)
    for warning in normal["warnings"][:3]:
        print(f"  tick {warning['tick']:>3}  {warning['text']!r}", file=out)
    print(f"contradictions        open {normal['contradictions']['open']}, "
          f"closed {normal['contradictions']['closed']} (none in this circuit)", file=out)
    print(f"summaries / known     {normal['summaries']} / {normal['known']} "
          f"(first used at tick {normal['knowing_tick']})", file=out)
    print(f"lessons               {normal['reliability']}", file=out)

    restart = report["restart"]
    print("", file=out)
    print("after restart", file=out)
    print(f"tick clock            {restart['tick_after_restart']}", file=out)
    print(f"adaptation            {restart['adaptation']} -> "
          f"{restart['adaptation_after_ticks']}", file=out)
    print(f"association           {restart['warnings_map']} "
          f"({restart['association_observations']} -> "
          f"{restart['association_observations_after_ticks']} observations)", file=out)
    print(f"open conflicts        {restart['open_conflicts']}", file=out)
    print(f"summaries / known     {restart['summaries']} / {restart['known']}", file=out)
    print(f"consume@tea           {restart['consume@tea']} "
          f"({restart['consume_attempts']} attempts in 8 ticks)", file=out)
    print(f"warnings              {len(restart['warnings'])}", file=out)
    for warning in restart["warnings"][:2]:
        print(f"  tick {warning['tick']:>3}  {warning['text']!r}", file=out)

    conflict = report["conflict"]
    print("", file=out)
    print("forced Möbius disagreement", file=out)
    for step in conflict["steps"]:
        print(f"  tick {step['tick']}  {step['status']:<11} {step['action']:<8} "
              f"{step['target']:<13} open {step['open']} closed {step['closed']}", file=out)
        if step["text"]:
            print(f"        {step['text']!r}", file=out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Show the wired engines in the tick.")
    parser.add_argument("--ticks", type=int, default=40, help="normal-run ticks (default 40)")
    parser.add_argument("--json", action="store_true", help="print the raw report")
    args = parser.parse_args(argv)

    # One run, one home: the restart half must come from the same store.
    report = normal_and_restart(args.ticks)
    report["conflict"] = conflict_scenario()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    else:
        summarise(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
