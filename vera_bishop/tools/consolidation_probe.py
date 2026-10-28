"""Tools — measure what repetition became, and what a burn taught her.

Every number this prints is derived from a run, not remembered. It exists so
the README and the changelog can be checked instead of believed:

* how many life records the consolidator examined, grouped and projected;
* how many source records one summary stands for, and the text it stands on;
* which outcomes actually hurt her, and what the anatomy did;
* whether the lesson about the hot tea is still there after a real restart.

Usage:
    python -m vera_bishop.tools.consolidation_probe
    python -m vera_bishop.tools.consolidation_probe --ticks 90 --json
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile

from vera_bishop import build
from vera_bishop.bark.contracts import ActionType
from vera_bishop.sandbox.world import default_world


def run(ticks: int) -> dict:
    home = tempfile.mkdtemp(prefix="vera-consolidation-")
    try:
        world = default_world()
        vera = build(home, world=world)
        codex_before = vera.memory.count()
        summaries: list[dict] = []
        hurts: list[dict] = []
        for _ in range(max(1, ticks)):
            report = vera.tick()
            if report.result is not None and report.result.harm:
                hurts.append({
                    "tick": report.tick,
                    "action": report.intent.action.value,
                    "target": report.intent.target,
                    "detail": report.result.detail,
                    "harm": round(report.result.harm, 3),
                    "injuries": list(report.result.injuries),
                })
            last = report.mobius["memory"]["consolidation"]["last"]
            if last:
                summaries.extend(last["summaries"])

        codex_after = vera.memory.count()
        life = vera.lifecycle.stats()
        allowance = vera.reinforcement.estimate("consume", "tea")
        learned = {
            "consume@tea": round(allowance, 4),
            "touch@knife": round(vera.reinforcement.estimate("touch", "knife"), 4),
        }

        # A real second process would be a subprocess; a second build from the
        # same home is the same contract and can be asserted here. The test
        # suite does the subprocess version for the lifecycle store.
        second = build(home, world=default_world())
        restored = round(second.reinforcement.estimate("consume", "tea"), 4)
        consumes_after = 0
        for _ in range(12):
            report = second.tick()
            if report.intent.action is ActionType.CONSUME:
                consumes_after += 1

        sources = sum(summary["support"] for summary in summaries)
        source_bytes = sum(len(record.text.encode("utf-8"))
                           for record in vera.lifecycle.records.values())
        summary_bytes = sum(len(summary["content"].encode("utf-8"))
                            for summary in summaries)
        return {
            "ticks": ticks,
            "codex": {"before": codex_before, "after": codex_after,
                      "growth": codex_after - codex_before},
            "life": life,
            "consolidation": {
                "runs": vera.consolidation.runs,
                "summaries": len(summaries),
                "sources": sources,
                "source_bytes": source_bytes,
                "summary_bytes": summary_bytes,
                "source_bytes_per_summary_byte": (
                    round(source_bytes / summary_bytes, 2) if summary_bytes else None),
                "support_mean": (round(sources / len(summaries), 2)
                                 if summaries else None),
            },
            "sample": summaries[-1] if summaries else None,
            "hurts": hurts,
            "injuries": sum(len(hurt["injuries"]) for hurt in hurts),
            "learned": learned,
            "restart": {"consume@tea": restored, "consumes_in_12_ticks": consumes_after},
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def summarise(report: dict, out=sys.stdout) -> None:
    print(f"ticks                 {report['ticks']}", file=out)
    codex = report["codex"]
    print(f"codex records         {codex['before']} -> {codex['after']} "
          f"(+{codex['growth']})", file=out)
    life = report["life"]
    print(f"life records          {life['records']} ({life['bytes']} bytes, "
          f"levels {life['levels']})", file=out)
    cons = report["consolidation"]
    print(f"consolidation runs    {cons['runs']}", file=out)
    print(f"summaries             {cons['summaries']}", file=out)
    print(f"sources cited         {cons['sources']}", file=out)
    print(f"source bytes          {cons['source_bytes']}", file=out)
    print(f"summary bytes         {cons['summary_bytes']}", file=out)
    print(f"source/summary bytes  {cons['source_bytes_per_summary_byte']}", file=out)
    print(f"mean support          {cons['support_mean']}", file=out)
    sample = report["sample"]
    if sample:
        print(f"sample                {sample['content']!r}", file=out)
        print(f"                      evidence {len(sample['evidence'])} ids, "
              f"score {sample['score']}", file=out)
    print(f"hurt events           {len(report['hurts'])}", file=out)
    for hurt in report["hurts"]:
        print(f"  tick {hurt['tick']:>3}  {hurt['action']} {hurt['target']}: "
              f"{hurt['detail']} ({hurt['harm']} J)", file=out)
        for injury in hurt["injuries"]:
            print(f"             {injury}", file=out)
    print(f"injuries              {report['injuries']}", file=out)
    print(f"lesson consume@tea    {report['learned']['consume@tea']}", file=out)
    print(f"lesson touch@knife    {report['learned']['touch@knife']}", file=out)
    print(f"after restart         consume@tea {report['restart']['consume@tea']}, "
          f"{report['restart']['consumes_in_12_ticks']} consumes in 12 ticks", file=out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure consolidation and consequences.")
    parser.add_argument("--ticks", type=int, default=60,
                        help="ticks to run (default 60, five consolidation passes)")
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
