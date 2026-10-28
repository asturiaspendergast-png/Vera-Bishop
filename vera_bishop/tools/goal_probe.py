"""Tools — measure standing goals: steering, completion, abandonment, restart.

A goal is only real if it changes a tick and then gets out of the way. This
probe prints what happened, not what should have happened:

* the tick where the intention pre-empted the ladder's own choice;
* when ``look`` completed and when ``move`` completed on arrival;
* an unreachable intention abandoned exactly when its window closed;
* the ledger reopened from disk, with deadlines and outcomes intact.

One visible object, out of reach, in an otherwise empty room: the only thing a
goal can displace is the executive's own "walk toward it" rule.

Usage:
    python -m vera_bishop.tools.goal_probe
    python -m vera_bishop.tools.goal_probe --ticks 14 --json
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from typing import Any

from vera_bishop import build
from vera_bishop.sandbox.world import Thing, World


def coin_room() -> World:
    world = World(ambient_light=0.5, humidity=0.5, temperature=0.5)
    world.add_thing(Thing("coin", 4.0, 1.5, brightness=0.6, contrast=0.7,
                          saturation=0.4))
    return world


def run(ticks: int = 10) -> dict[str, Any]:
    home = tempfile.mkdtemp(prefix="vera-goals-")
    try:
        vera = build(home, world=coin_room())
        look = vera.goals.add("watch the coin", source="probe", action="look",
                              target="coin", tick=vera.tick_count, ttl=40)
        move = vera.goals.add("go to the coin", source="probe", action="move",
                              target="coin", tick=vera.tick_count, ttl=40)
        ghost = None
        actions: list[dict[str, Any]] = []

        for _ in range(max(1, ticks)):
            tick = vera.tick_count + 1
            if ghost is None and not look.open and not move.open:
                # Seed the unreachable intention once the reachable ones are done.
                ghost = vera.goals.add("watch the ghost", source="probe",
                                       action="look", target="ghost",
                                       tick=vera.tick_count, ttl=2)
            report = vera.tick()
            actions.append({
                "tick": report.tick,
                "action": report.intent.action.value,
                "target": report.intent.target,
                "goal": (report.intent.parameters or {}).get("goal"),
                "reason": report.intent.reason,
                "completed": report.mobius["goals"]["last"]["completed"],
                "abandoned": report.mobius["goals"]["last"]["abandoned"],
            })

        before = vera.goals.snapshot()
        reopened = build(home, world=coin_room())
        after = reopened.goals.snapshot()
        return {
            "ticks": vera.tick_count,
            "goals": [g.to_dict() for g in vera.goals.goals],
            "actions": actions,
            "counts": before["counts"],
            "restart": {
                "counts": after["counts"],
                "goals": [{"goal_id": g.goal_id, "status": g.status,
                           "deadline_tick": g.deadline_tick} for g in reopened.goals.goals],
            },
            "look": look.goal_id,
            "move": move.goal_id,
            "ghost": ghost.goal_id if ghost is not None else None,
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def summarise(report: dict[str, Any]) -> None:
    print(f"ticks run             {report['ticks']}")
    for entry in report["actions"]:
        goal = entry["goal"] or "-"
        print(f"  tick {entry['tick']:>3}  {entry['action']:<8} {entry['target']:<6} "
              f"goal={goal:<14} {entry['reason'][:52]}")
        for closed in entry["completed"]:
            print(f"             completed {closed}")
        for closed in entry["abandoned"]:
            print(f"             abandoned {closed}")
    print(f"look goal             {report['look']}")
    print(f"move goal             {report['move']}")
    print(f"unreachable goal      {report['ghost']}")
    print(f"final counts          {report['counts']}")
    print(f"after restart         {report['restart']['counts']}")
    for goal in report["restart"]["goals"]:
        print(f"  restored            {goal['goal_id']:<18} {goal['status']:<9} "
              f"deadline {goal['deadline_tick']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure standing intentions.")
    parser.add_argument("--ticks", type=int, default=10, help="ticks to run (default 10)")
    parser.add_argument("--json", action="store_true", help="print the raw report")
    args = parser.parse_args(argv)

    report = run(args.ticks)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    else:
        summarise(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
