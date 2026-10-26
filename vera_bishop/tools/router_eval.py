"""Measure the router against a labelled set, instead of assuming it is right.

The router's own docstring says its rules are surface-form and will misroute
paraphrase. That is a claim, and a claim without a number is a story. This
script turns it into two numbers and a list:

* **core accuracy** — the requests the rules are supposed to handle;
* **known-hard accuracy** — phrasing they are not expected to catch, reported
  separately so it can neither flatter nor be hidden by the core figure;
* **rule usage** — how often each rule fired, which exposes a rule that never
  fires (dead) or one that swallows everything (too broad).

Every mismatch is printed with the route it produced, so the failure is readable
rather than merely counted.

Usage::

    python3 vera_bishop/tools/router_eval.py
    python3 vera_bishop/tools/router_eval.py --json
    python3 vera_bishop/tools/router_eval.py --show-known-hard
"""
from __future__ import annotations

from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from vera_bishop.branches.action.router import DEFAULT_RULES, Router  # noqa: E402

GOLD = Path(__file__).resolve().parents[1] / "tests" / "data" / "routing_gold.json"
OWNER = {
    "unit-conversion": "units",
    "arithmetic-expression": "arithmetic",
    "symbolic-algebra": "symbolic",
    "code": "code",
    "curriculum": "curriculum",
    "empty": "direct",
    "direct": "direct",
}


def load_cases(path: Path = GOLD) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def evaluate(cases: list[dict]) -> list[dict]:
    router = Router()
    outcomes = []
    for case in cases:
        decision = router.decide(case["text"])
        outcomes.append(
            {
                **case,
                "route": decision.route.value,
                "rule": decision.rule,
                "correct": decision.route.value == case["expected"],
            }
        )
    return outcomes


def summarise(outcomes: list[dict]) -> dict:
    core = [item for item in outcomes if not item["hard"]]
    hard = [item for item in outcomes if item["hard"]]

    def ratio(group: list[dict]) -> float | None:
        return sum(1 for item in group if item["correct"]) / len(group) if group else None

    usage: dict[str, int] = {}
    for item in outcomes:
        usage[item["rule"]] = usage.get(item["rule"], 0) + 1

    return {
        "n": len(outcomes),
        "core_n": len(core),
        "core_accuracy": ratio(core),
        "hard_n": len(hard),
        "hard_accuracy": ratio(hard),
        "rule_usage": usage,
        "dead_rules": [rule.name for rule in DEFAULT_RULES if rule.name not in usage],
    }


def print_report(outcomes: list[dict], stats: dict, show_hard: bool) -> None:
    core = [item for item in outcomes if not item["hard"]]
    hard = [item for item in outcomes if item["hard"]]

    def pct(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.0%}"

    print("routing accuracy")
    print(f"  core       {sum(1 for i in core if i['correct'])}/{len(core)}  {pct(stats['core_accuracy'])}")
    print(f"  known-hard {sum(1 for i in hard if i['correct'])}/{len(hard)}  {pct(stats['hard_accuracy'])}  (reported, not counted)")
    print()
    print("rule usage")
    for rule in DEFAULT_RULES:
        count = stats["rule_usage"].get(rule.name, 0)
        flag = "  <- never fires" if count == 0 else ""
        print(f"  {rule.name:<22} {count:>3}{flag}")
    print()

    misses = [item for item in core if not item["correct"]]
    if misses:
        print(f"core misses ({len(misses)}):")
        for item in misses:
            print(f"  {item['id']:<4} {item['text']!r}")
            print(f"       expected {item['expected']}, routed {item['route']} via {item['rule']}")
        print()
    else:
        print("core misses: none")
        print()

    if show_hard and hard:
        print("known-hard cases (never expected to pass):")
        for item in hard:
            mark = "ok  " if item["correct"] else "miss"
            print(f"  {mark} {item['id']:<4} {item['text']!r}")
            print(f"        expected {item['expected']}, routed {item['route']} via {item['rule']}")
            if item.get("why"):
                print(f"        why: {item['why']}")
        print()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure QAZ/Vera routing accuracy.")
    parser.add_argument("--gold", default=str(GOLD), help="labelled cases")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--show-known-hard", action="store_true", help="list the hard cases too")
    args = parser.parse_args(argv)

    outcomes = evaluate(load_cases(Path(args.gold)))
    stats = summarise(outcomes)

    if args.json:
        print(
            json.dumps(
                {"summary": stats, "outcomes": outcomes},
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0 if (stats["core_accuracy"] or 0) >= 1.0 else 1

    print_report(outcomes, stats, args.show_known_hard)
    return 0 if (stats["core_accuracy"] or 0) >= 1.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
