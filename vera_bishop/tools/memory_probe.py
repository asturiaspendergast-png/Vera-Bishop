"""Measure recollection: does recall change what she does?

    python -m vera_bishop.tools.memory_probe --ticks 60

This is a measurement, not a demo. It runs the real loop in the real sandbox,
counts how often memory produced a cue and how often a cue moved her, and shows
the first few decisions with their reasons so the numbers can be read against
the sentences that caused them.

What it does *not* claim: that a memory-guided move was the right move. Nothing
here scores outcomes; it counts whether stored experience was consulted and
acted on at all.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile

from ..branches.memory.recollection import Recollection
from ..sandbox.world import default_world
from ..trunk.loop import VeraLoop
from ..branches.memory.codex_bridge import CodexBridge


def run(ticks: int) -> dict:
    home = tempfile.mkdtemp(prefix="vera-probe-")
    try:
        vera = VeraLoop(default_world(), CodexBridge(home))
        reports = vera.run(ticks)
        queries = with_hits = moved = 0
        examples: list[dict] = []
        for report in reports:
            memory = report.mobius.get("memory", {})
            if not memory:
                continue
            queries += 1
            if memory.get("hits"):
                with_hits += 1
            if memory.get("used"):
                moved += 1
                if len(examples) < 5:
                    examples.append({"tick": report.tick, "query": memory.get("query"),
                                     "target": memory.get("used"), "reason": report.intent.reason,
                                     "sightings": (memory.get("cues") or [{}])[0].get("sightings")})
        final = Recollection.from_hits(vera.memory.recall("lamp", limit=8))
        return {
            "ticks": ticks,
            "records": vera.memory.count(),
            "recall_queries": queries,
            "queries_with_hits": with_hits,
            "memory_guided_moves": moved,
            "cue_subjects_at_end": len(final),
            "examples": examples,
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure whether recall informs decisions.")
    parser.add_argument("--ticks", type=int, default=60)
    parser.add_argument("--json", default=None, help="write the numbers to this path")
    args = parser.parse_args(argv)

    result = run(max(1, args.ticks))
    print(f"ticks                {result['ticks']}")
    print(f"codex records        {result['records']}")
    print(f"recall calls         {result['recall_queries']}")
    print(f"  with any hit       {result['queries_with_hits']}")
    print(f"memory-guided moves  {result['memory_guided_moves']}")
    print(f"cue subjects at end  {result['cue_subjects_at_end']}")
    for example in result["examples"]:
        print(f"  tick {example['tick']:03d}  asked {example['query']!r} -> {example['target']!r}")
        print(f"            {example['reason']}")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2)
        print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
