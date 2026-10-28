"""Tools — measure intentions derived from her own consolidated memory.

The claim is not "the ledger accepts a goal". It is that a default run turns a
consolidated pattern into an intention, acts on it, keeps it across a restart,
and does not silently lose it when the goal write is the one that fails.

Printed as measured, on fresh homes:

* **derive** — the first summary, the goal it produced, and the tick on which
  the executive actually acted on it, with the reason string quoted;
* **restart** — the ledger reopened from disk, the derivation clock restored,
  and which derived goals were pursued afterwards;
* **lost goal write** — the summaries are on disk and the intention is not
  (simulated by restoring the ``intentions.json`` from before the derive tick);
  the next tick re-derives it from the persisted summaries and acts on it;
* **off** — the same run with ``derive_goals=False``, to show the difference is
  the feature and not the fixture.

Usage:
    python -m vera_bishop.tools.goal_derivation_probe
    python -m vera_bishop.tools.goal_derivation_probe --ticks 24 --json
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from vera_bishop import build


def _derived(vera) -> list[dict[str, Any]]:
    return [g.to_dict() for g in vera.goals.goals if g.source == "consolidation"]


def _pursuits(vera, ticks: int) -> list[dict[str, Any]]:
    out = []
    for _ in range(ticks):
        report = vera.tick()
        goal_id = (report.intent.parameters or {}).get("goal")
        if goal_id:
            out.append({"tick": report.tick, "goal": goal_id,
                        "action": report.intent.action.value,
                        "target": report.intent.target,
                        "reason": report.intent.reason})
    return out


def derive_scenario(ticks: int) -> dict[str, Any]:
    home = tempfile.mkdtemp(prefix="vera-derive-probe-")
    try:
        vera = build(home)
        first_goal = None
        first_pursuit = None
        for _ in range(max(6, ticks)):
            report = vera.tick()
            if first_goal is None:
                made = report.mobius["goals"]["derived_now"]
                if made is not None:
                    first_goal = made
            goal_id = (report.intent.parameters or {}).get("goal")
            if first_pursuit is None and goal_id:
                first_pursuit = {"tick": report.tick, "goal": goal_id,
                                 "action": report.intent.action.value,
                                 "target": report.intent.target,
                                 "reason": report.intent.reason}
        before = [(s.subject, s.support, s.last_tick)
                  for s in vera.consolidation.summaries[:4]]
        return {
            "ticks": vera.tick_count,
            "summaries": len(vera.consolidation.summaries),
            "summary_sample": before,
            "first_goal": first_goal,
            "first_pursuit": first_pursuit,
            "derived": _derived(vera),
            "derived_clock": vera.state()["goals"]["derived"],
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def restart_scenario(ticks: int) -> dict[str, Any]:
    home = tempfile.mkdtemp(prefix="vera-derive-restart-")
    try:
        vera = build(home)
        # Stop as soon as memory has proposed something, so the restart lands
        # while the intention is still open rather than after it has finished.
        for _ in range(max(4, ticks)):
            vera.tick()
            if _derived(vera):
                break
        before = _derived(vera)
        clock = dict(vera.state()["goals"]["derived"])

        again = build(home)
        resumed = again.tick_count
        restored = _derived(again)
        pursued = _pursuits(again, 6)
        return {
            "ticks": vera.tick_count,
            "before_restart": before,
            "after_restart": restored,
            "derived_clock": clock,
            "resumed_at": resumed,
            "pursued": pursued,
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def lost_write_scenario(ticks: int) -> dict[str, Any]:
    home = tempfile.mkdtemp(prefix="vera-derive-lost-")
    try:
        vera = build(home)
        # Stop on the tick before the first derivation, so the save can be
        # rolled back to exactly what was on disk at that moment.
        while vera.tick_count < max(2, ticks) and not _derived(vera):
            if Path(home, "intentions.json").is_file() and vera.tick_count >= 11:
                break
            vera.tick()
        saved = Path(home, "intentions.json").read_bytes()
        tick = vera.tick()
        made = _derived(vera)
        on_disk = json.loads(Path(home, "intentions.json").read_text(encoding="utf-8"))
        goal_ids_on_disk = [g["goal_id"] for g in on_disk["goals"]
                            if g["source"] == "consolidation"]

        # The crash: the summaries and the body survived, this file did not.
        Path(home, "intentions.json").write_bytes(saved)
        again = build(home)
        lost = _derived(again)
        rederived_at = None
        pursued: list[dict[str, Any]] = []
        for _ in range(5):
            report = again.tick()
            if rederived_at is None and report.mobius["goals"]["derived_now"] is not None:
                rederived_at = report.tick
            goal_id = (report.intent.parameters or {}).get("goal")
            if goal_id:
                pursued.append({"tick": report.tick,
                                "action": report.intent.action.value,
                                "target": report.intent.target,
                                "reason": report.intent.reason})
        healed = pursued
        return {
            "derive_tick": tick.tick,
            "rederived_at": rederived_at,
            "derived": made,
            "saved_on_disk": goal_ids_on_disk,
            "surviving": [g.to_dict() for g in lost],
            "replayed_ticks": [p["tick"] for p in healed],
            "pursued": healed,
            "rederived": _derived(again),
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def off_scenario(ticks: int) -> dict[str, Any]:
    home = tempfile.mkdtemp(prefix="vera-derive-off-")
    try:
        vera = build(home, derive_goals=False)
        actions = []
        for _ in range(max(4, ticks)):
            report = vera.tick()
            actions.append((report.tick, report.intent.action.value,
                            report.intent.target, report.intent.reason))
        return {
            "ticks": vera.tick_count,
            "summaries": len(vera.consolidation.summaries),
            "derived": _derived(vera),
            "goal_counts": vera.state()["goals"]["counts"],
            "last_actions": actions[-3:],
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def run(ticks: int = 20) -> dict[str, Any]:
    return {
        "derive": derive_scenario(ticks),
        "restart": restart_scenario(ticks),
        "lost_write": lost_write_scenario(ticks),
        "off": off_scenario(ticks),
    }


def summarise(report: dict[str, Any]) -> None:
    derive = report["derive"]
    print(f"derive                {derive['summaries']} summaries after {derive['ticks']} ticks")
    print(f"  sample              {derive['summary_sample']}")
    goal = derive["first_goal"]
    print(f"  first derived goal   {goal['goal_id'] if goal else '-'}")
    if goal:
        print(f"                      action={goal['action']} target={goal['target']}")
    pursuit = derive["first_pursuit"]
    if pursuit:
        print(f"  first pursued        tick {pursuit['tick']}  {pursuit['action']} "
              f"{pursuit['target']}")
        print(f"                      {pursuit['reason']}")
    print(f"  derived clock        {derive['derived_clock']}")

    restart = report["restart"]
    print(f"restart               resumed at {restart['resumed_at']}  "
          f"derived before {len(restart['before_restart'])} -> "
          f"after {len(restart['after_restart'])}")
    print(f"  clock               {restart['derived_clock']}")
    if restart["after_restart"]:
        for restored in restart["after_restart"]:
            print(f"  restored             {restored['goal_id']:<18} {restored['status']:<9} "
                  f"deadline {restored['deadline_tick']}")
    for item in restart["pursued"]:
        print(f"  pursued              tick {item['tick']}  {item['action']} {item['target']}")

    lost = report["lost_write"]
    print(f"lost goal write       derive tick {lost['derive_tick']}  "
          f"on disk {lost['saved_on_disk']}")
    print(f"  after restoring     {len(lost['surviving'])} derived goal(s) survive; "
          f"re-derived at tick {lost['rederived_at']}")
    for item in lost["pursued"]:
        print(f"  re-derived+pursued   tick {item['tick']}  {item['action']} {item['target']}")
    if not lost["pursued"]:
        print("  re-derived+pursued   none within four ticks")

    off = report["off"]
    print(f"derivation off        {off['summaries']} summaries, "
          f"{len(off['derived'])} derived, counts {off['goal_counts']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure intentions derived from memory.")
    parser.add_argument("--ticks", type=int, default=20, help="ticks per scenario (default 20)")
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
