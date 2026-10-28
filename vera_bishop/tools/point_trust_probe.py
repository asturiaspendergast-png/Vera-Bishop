"""Tools — measure the point ledger: true, false, and the objection.

The rule this measures is the owner's, not a metaphor:

* a remembered point is trusted only while its last known flag is ``true``;
* a point flagged ``false`` is not trusted, and a point with no record is not
  trusted either;
* when a true point is found empty, the flag flips and she says so out loud.

The default sandbox rarely makes a point false on its own — things do not
leave the room — so the probe removes the cat while she is not looking. That is
a controlled world, not a claim about the default one, and the probe says so.
What it measures is the mechanism: the flag transition, the goal that is
allowed while true, the goal that is refused while false, the persisted flag
across a process restart, and the re-verification when the thing comes back.

Usage:
    python -m vera_bishop.tools.point_trust_probe
    python -m vera_bishop.tools.point_trust_probe --json
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from typing import Any

from vera_bishop import build
from vera_bishop.branches.action.goals import GoalDerivation, GoalLedger
from vera_bishop.sandbox.world import Thing


def _summary_for(vera, subject: str):
    for summary in vera.consolidation.summaries:
        if summary.subject == subject:
            return summary
    return None


def _derive(vera, summary) -> dict[str, Any]:
    """Ask derivation the same question the loop asks, on a fresh ledger."""
    if summary is None:
        return {"goal": None, "reason": "no consolidated summary for the subject"}
    ledger = GoalLedger()
    goal = GoalDerivation().derive(
        ledger, [summary], tick=vera.tick_count,
        visible={}, position=(vera.body.x, vera.body.y),
        remembered=vera.points.trusted(),
    )
    return {
        "goal": goal.goal_id if goal is not None else None,
        "action": goal.action if goal is not None else None,
        "target": goal.target if goal is not None else None,
        "reason": goal.statement if goal is not None else None,
        "remembered": bool(goal is not None and goal.action == "move"),
        "derivation_reason": vera.points.snapshot()["trusted"],
    }


def run(ticks: int = 26) -> dict[str, Any]:
    home = tempfile.mkdtemp(prefix="vera-points-probe-")
    try:
        vera = build(home)
        vera.run(max(14, ticks))
        cat = vera.points.get("cat")
        summary = _summary_for(vera, "cat")
        observed = {
            "ticks": vera.tick_count,
            "flag": cat.flag if cat else None,
            "tags": list(cat.tags) if cat else [],
            "point": cat.point if cat else None,
            "summary": ({"support": summary.support, "last_tick": summary.last_tick}
                        if summary else None),
        }

        # Far away: the cat is out of sight, the point is true, so a goal exists.
        vera.body.x, vera.body.y = 7.0, 7.0
        trusted_goal = _derive(vera, summary)

        # The cat leaves while she is not looking; she walks to where it was.
        vera.world.things = [thing for thing in vera.world.things if thing.label != "cat"]
        vera.body.x, vera.body.y = cat.x, cat.y
        objection = None
        goal_state = {}
        for _ in range(12):
            report = vera.tick()
            goal_state = dict(report.mobius["goals"]["last"])
            if report.intent.target == "deception":
                objection = {
                    "tick": report.tick,
                    "action": report.intent.action.value,
                    "text": report.intent.parameters.get("text"),
                    "reason": report.intent.reason,
                }
                break
        cat = vera.points.get("cat")
        falsified = {
            "flag": cat.flag,
            "tags": list(cat.tags),
            "falsifications": cat.falsifications,
            "last_true_tick": cat.last_true_tick,
            "objection": objection,
            "pending": vera.points.snapshot()["pending"],
            "goal_abandoned": goal_state.get("abandoned", []),
        }

        # Still far away: the same summary cannot produce a goal from a false point.
        vera.body.x, vera.body.y = 7.0, 7.0
        refused_goal = _derive(vera, summary)

        # A restart: the world is rebuilt (the sandbox is not persisted), so the
        # cat is removed again to keep the fixture honest. The flag must persist.
        again = build(home)
        again.world.things = [thing for thing in again.world.things if thing.label != "cat"]
        again.tick()
        restarted = {
            "flag": again.points.get("cat").flag,
            "trusted": again.points.snapshot()["trusted"],
            "tags": list(again.points.get("cat").tags),
            "tick": again.tick_count,
        }

        # The cat comes back at a new point. Seeing it there is re-verification,
        # and the history of the lie is kept in the tags.
        again.world.add_thing(Thing("cat", 4.0, 1.0, brightness=0.6, contrast=0.75,
                                    saturation=0.5))
        again.body.x, again.body.y = 4.2, 1.0
        again.tick()
        back = again.points.get("cat")
        reverified = {
            "flag": back.flag,
            "tags": list(back.tags),
            "point": back.point,
            "sightings": back.sightings,
            "falsifications": back.falsifications,
        }

        again.body.x, again.body.y = 7.0, 7.0
        trusted_again = _derive(again, _summary_for(again, "cat"))

        return {
            "observed": observed,
            "goal_while_true": trusted_goal,
            "falsified": falsified,
            "goal_while_false": refused_goal,
            "restart": restarted,
            "reverified": reverified,
            "goal_after_reverify": trusted_again,
            "note": ("the default sandbox does not remove things, so the probe "
                     "takes the cat out to produce a true->false transition"),
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def summarise(report: dict[str, Any]) -> None:
    observed = report["observed"]
    print(f"observed              {observed['ticks']} ticks, cat {observed['tags']} "
          f"at {tuple(round(v, 1) for v in observed['point'])}")
    print(f"  summary             {observed['summary']}")
    goal = report["goal_while_true"]
    print(f"goal while true       {goal['goal'] or 'none'}  remembered={goal['remembered']}")
    print(f"  trusted points      {goal['derivation_reason']}")

    falsified = report["falsified"]
    objection = falsified["objection"]
    print(f"cat leaves            she walks to the remembered point")
    if objection:
        print(f"  objection           tick {objection['tick']} {objection['action']} "
              f"-> {objection['text']!r}")
    else:
        print("  objection           NONE within 12 ticks")
    print(f"  flag                {falsified['tags']} "
          f"(was tick {falsified['last_true_tick']}, "
          f"falsifications={falsified['falsifications']})")
    print(f"  pending             {falsified['pending']} (an objection is said once)")
    print(f"  goals abandoned     {falsified['goal_abandoned']}")

    refused = report["goal_while_false"]
    print(f"goal while false      {refused['goal'] or 'none'}  "
          f"remembered={refused['remembered']}")

    restarted = report["restart"]
    print(f"restart               tick {restarted['tick']}, flag={restarted['flag']} "
          f"{restarted['tags']}")
    print(f"  trusted after       {restarted['trusted']}")

    reverified = report["reverified"]
    print(f"cat returns           {reverified['tags']} at "
          f"{tuple(round(v, 1) for v in reverified['point'])} "
          f"(sightings={reverified['sightings']}, "
          f"falsifications={reverified['falsifications']})")
    after = report["goal_after_reverify"]
    print(f"goal after reverify   {after['goal'] or 'none'}  "
          f"remembered={after['remembered']}")
    print(f"note                  {report['note']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure point trust and objections.")
    parser.add_argument("--ticks", type=int, default=26,
                        help="ticks before the cat leaves (default 26)")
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
