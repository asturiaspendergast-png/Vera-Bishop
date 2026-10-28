"""Tools — measure the body's persistence and the tick's commit order.

The claim is not "body.json exists". It is that a restarted process wakes where
it stopped, keeps the damage and its healing schedule, never replays a tick it
already committed, and never loses or doubles the evidence of a tick it did not.

Three scenarios, each on a fresh home, printed as measured:

* **restart** — position, energy and pose before and after ``build(home)``;
  the injuries restored, and when the sprain actually heals;
* **crash after the commit** — the lifecycle write fails; the body file is
  already at tick N, the memory clock is still at N-1, and the restart resumes
  at N instead of replaying the tick;
* **crash before the commit** — the body write fails on the tick that burns
  her; the evidence is already on disk, the restart resumes one tick earlier,
  and replaying that tick leaves ``causal.json`` byte-identical.

Usage:
    python -m vera_bishop.tools.body_probe
    python -m vera_bishop.tools.body_probe --ticks 8 --json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from vera_bishop import build
from vera_bishop.bark.contracts import ActionType
from vera_bishop.sandbox.world import Thing, World, default_world


def hot_room() -> World:
    world = World(ambient_light=0.5, humidity=0.5, temperature=0.5)
    world.add_thing(Thing("hearth_stone", 1.1, 1.0, brightness=0.5, contrast=0.5,
                          saturation=0.3, solid=True, heat=0.9))
    return world


def _body(vera) -> dict[str, Any]:
    return {
        "x": round(vera.body.x, 4),
        "y": round(vera.body.y, 4),
        "energy": round(vera.body.energy, 4),
        "pose": vera.body.pose,
    }


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _evidence(vera) -> int:
    link = vera.scaffold.causal.get("touch:hearth_stone", "harm")
    return 0 if link is None else len(link.evidence)


def restart_scenario(ticks: int) -> dict[str, Any]:
    home = tempfile.mkdtemp(prefix="vera-body-probe-")
    try:
        vera = build(home, world=default_world())
        vera.run(max(1, ticks))
        vera.avatar.injure(60.0, joint="ankle_l")
        vera.tick()
        before = _body(vera)
        injuries = [injury.to_dict() for injury in vera.avatar.anatomy.injuries]
        pain_before = round(vera.avatar.anatomy.pain, 4)
        healed_at = next(i.healed_at for i in vera.avatar.anatomy.injuries
                         if i.severity.value == "sprain")

        again = build(home, world=default_world())
        after = _body(again)
        resumed_at = again.tick_count
        pain_after = round(again.avatar.anatomy.pain, 4)
        sprain = next(i for i in again.avatar.anatomy.injuries if i.severity.value == "sprain")
        for _ in range((healed_at or 0) + 10):
            if sprain.healed:
                break
            again.tick()
        return {
            "ticks": vera.tick_count,
            "before": before,
            "after_restart": after,
            "same_body": before == after,
            "resumed_at": resumed_at,
            "injuries": injuries,
            "pain_before": pain_before,
            "pain_after": pain_after,
            "healed_at": healed_at,
            "healed_after_restart": sprain.healed,
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def crash_after_commit(ticks: int) -> dict[str, Any]:
    home = tempfile.mkdtemp(prefix="vera-body-crash1-")
    try:
        vera = build(home, world=default_world())
        vera.run(max(1, ticks))
        settled = vera.tick_count

        def power_cut(*_args, **_kwargs):
            raise IOError("power cut before the lifecycle write")

        vera.lifecycle.save = power_cut
        try:
            vera.tick()
        except IOError:
            pass
        committed = json.loads((Path(home) / "body.json").read_text(encoding="utf-8"))["tick"]
        memory = json.loads((Path(home) / "memory_lifecycle.json").read_text(encoding="utf-8"))["tick"]

        again = build(home, world=default_world())
        resumed = again.tick_count
        return {
            "settled_tick": settled,
            "body_committed_tick": committed,
            "memory_saved_tick": memory,
            "resumed_tick": resumed,
            "adopted_commit": resumed == committed,
            "next_tick": again.tick().tick,
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def crash_before_commit(ticks: int) -> dict[str, Any]:
    home = tempfile.mkdtemp(prefix="vera-body-crash2-")
    try:
        clean = build(home, world=hot_room())
        burn_tick = None
        for _ in range(max(2, ticks)):
            report = clean.tick()
            if report.intent.action is ActionType.TOUCH and report.result.harm > 0:
                burn_tick = report.tick
                break
        if burn_tick is None:
            return {"burn_tick": None, "note": f"no burn within {max(2, ticks)} ticks"}

        home = tempfile.mkdtemp(prefix="vera-body-crash2b-")
        wounded = build(home, world=hot_room())

        def power_cut(*_args, **_kwargs):
            raise IOError("power cut before the body commit")

        for _ in range(burn_tick - 1):
            wounded.tick()
        start = _body(wounded)
        wounded.body_store.commit = power_cut
        try:
            wounded.tick()
        except IOError:
            pass
        evidence = _evidence(wounded)
        causal = (Path(home) / "causal.json").read_bytes()
        digest = _digest(Path(home) / "causal.json")

        again = build(home, world=hot_room())
        resumed = again.tick_count
        replay = again.tick()
        return {
            "burn_tick": burn_tick,
            "evidence_after_crash": evidence,
            "resumed_tick": resumed,
            "body_before_burn": start,
            "replay_tick": replay.tick,
            "replay_action": replay.intent.action.value,
            "evidence_after_replay": _evidence(again),
            "causal_unchanged": (Path(home) / "causal.json").read_bytes() == causal,
            "causal_digest": digest,
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def run(ticks: int = 8) -> dict[str, Any]:
    return {
        "restart": restart_scenario(ticks),
        "crash_after_commit": crash_after_commit(ticks),
        "crash_before_commit": crash_before_commit(ticks),
    }


def summarise(report: dict[str, Any]) -> None:
    restart = report["restart"]
    print(f"restart               ticks {restart['ticks']} -> resumed at {restart['resumed_at']}")
    print(f"  body before         {restart['before']}")
    print(f"  body after          {restart['after_restart']}")
    print(f"  identical           {restart['same_body']}")
    print(f"  pain                {restart['pain_before']} -> {restart['pain_after']}")
    print(f"  sprain healed_at    tick {restart['healed_at']}  "
          f"healed after restart: {restart['healed_after_restart']}")

    after = report["crash_after_commit"]
    print(f"crash after commit    settled {after['settled_tick']}  "
          f"body {after['body_committed_tick']}  memory {after['memory_saved_tick']}")
    print(f"  resumed at          {after['resumed_tick']}  "
          f"adopted commit={after['adopted_commit']}  next tick {after['next_tick']}")

    before = report["crash_before_commit"]
    if before.get("burn_tick") is None:
        print(f"crash before commit   {before.get('note')}")
        return
    print(f"crash before commit   burn tick {before['burn_tick']}  "
          f"evidence on disk {before['evidence_after_crash']}")
    print(f"  replay              tick {before['replay_tick']} "
          f"{before['replay_action']}  evidence {before['evidence_after_replay']}")
    print(f"  causal.json         {before['causal_digest']}  "
          f"unchanged by replay: {before['causal_unchanged']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure body persistence and commit order.")
    parser.add_argument("--ticks", type=int, default=8, help="ticks per scenario (default 8)")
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
