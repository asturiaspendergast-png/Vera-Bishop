"""Tools — the memory lifecycle, measured.

    python -m vera_bishop.tools.memory_demo

Every number this prints comes from the store itself, not from a model and not
from a wall clock. The demo reads a record's *stored* text when it reports a
level, because calling ``recall()`` would rehearse the record and change the
decay it is trying to describe. Reinforcement is measured separately, on twins.
"""
from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from typing import Any

from ..branches.memory.lifecycle import DEFAULT_THRESHOLDS, MemoryLifecycle, fidelity

KIND = "percept"
SUBJECT = "cat"
VERB = "saw"
DETAIL = "at (3.1, 2.0)"


def _write(store: MemoryLifecycle, tick: int = 0):
    return store.write(kind=KIND, subject=SUBJECT, verb=VERB, detail=DETAIL,
                       salience=0.5, tick=tick)


def decay_table(limit: int = 400) -> dict[str, Any]:
    """Walk one record to the floor, capturing the first tick at each level."""
    store = MemoryLifecycle(seed=7)
    record = _write(store)
    original = record.text
    seen: dict[int, dict[str, Any]] = {}
    for tick in range(limit + 1):
        if tick:
            store.advance(1)
        if record.level in seen:
            continue
        seen[record.level] = {
            "level": record.level_name,
            "at_tick": store.tick,
            "effective_age": round(store.effective_age(record), 2),
            "bytes": record.nbytes,
            "fidelity": fidelity(original, record.text),
            "text": record.text,
        }
    rows = [seen[level] for level in sorted(seen)]
    return {"original": original, "original_bytes": len(original.encode("utf-8")),
            "thresholds": list(store.thresholds), "levels": rows,
            "final_records": len(store), "final_level": record.level_name,
            "final_text": record.text}


def twins(ticks: int = 120, rehearsals: tuple[int, ...] = (20, 40, 60)) -> dict[str, Any]:
    """Two identical memories; one is recalled, the other is left alone."""
    plain = MemoryLifecycle(seed=7)
    plain_record = _write(plain)
    kept = MemoryLifecycle(seed=7)
    kept_record = _write(kept)
    checkpoints: list[dict[str, Any]] = []
    for tick in range(1, ticks + 1):
        plain.advance(1)
        kept.advance(1)
        if tick in rehearsals:
            checkpoints.append({
                "tick": tick,
                "plain_age": round(plain.effective_age(plain_record), 2),
                "kept_age_before_recall": round(kept.effective_age(kept_record), 2),
            })
            kept.recall(kept_record.record_id, tick=kept.tick)
    return {
        "at_tick": ticks,
        "unrehearsed": {"level": plain_record.level_name, "bytes": plain_record.nbytes,
                        "effective_age": round(plain.effective_age(plain_record), 2),
                        "rehearsals": plain_record.rehearsals,
                        "text": plain_record.text},
        "rehearsed": {"level": kept_record.level_name, "bytes": kept_record.nbytes,
                      "effective_age": round(kept.effective_age(kept_record), 2),
                      "rehearsals": kept_record.rehearsals,
                      "text": kept_record.text},
        "checkpoints": checkpoints,
    }


def spacing() -> dict[str, Any]:
    """The same elapsed ticks cost less after a second recall than after a first."""
    store = MemoryLifecycle(seed=7)
    record = _write(store)
    store.advance(20)
    store.recall(record.record_id)
    first_start = store.tick
    store.advance(40)
    first_age = round(store.effective_age(record), 3)
    store.recall(record.record_id)
    second_start = store.tick
    store.advance(40)
    second_age = round(store.effective_age(record), 3)
    return {
        "first_interval": {"from": first_start, "to": first_start + 40,
                           "effective_age": first_age},
        "second_interval": {"from": second_start, "to": second_start + 40,
                            "effective_age": second_age},
        "age_ratio": round(second_age / first_age, 4) if first_age else None,
    }


def force(attempts: int = 3) -> dict[str, Any]:
    """Effortful reconstruction: rising cost, falling fidelity, never the original."""
    store = MemoryLifecycle(seed=7)
    record = _write(store)
    original = record.text
    store.advance(400)
    rows = []
    for _ in range(attempts):
        before = store.effort
        recall = store.force_recall(record.record_id)
        rows.append({
            "attempt": record.force_count,
            "cost": recall.cost,
            "effort_before": round(before, 3),
            "effort_left": round(recall.effort_left, 3),
            "fidelity": fidelity(original, recall.content),
            "reconstructed": recall.reconstructed,
            "level": recall.level_name,
            "content": recall.content,
        })
        store.advance(5)  # a little time buys a little more effort
    return {"stored_level": record.level_name, "stored_text": record.text,
            "original": original, "attempts": rows,
            "total_effort": round(record.effort_spent, 3)}


def restart() -> dict[str, Any]:
    """A new process (a new object over the same file) keeps level and anchor."""
    home_context = tempfile.TemporaryDirectory(prefix="vera-memory-demo-")
    home = Path(home_context.name)
    store = MemoryLifecycle(seed=7, path=home / "memory_lifecycle.json")
    record = _write(store)
    store.advance(140)
    before = {
        "tick": store.tick,
        "level": record.level_name,
        "anchor": record.anchor,
        "effective_age": round(store.effective_age(record), 3),
        "text": record.text,
        "bytes": record.nbytes,
    }
    store.save()
    reopened = MemoryLifecycle.open(home)
    after_record = reopened.get(record.record_id)
    after = {
        "tick": reopened.tick,
        "level": after_record.level_name,
        "anchor": after_record.anchor,
        "effective_age": round(reopened.effective_age(after_record), 3),
        "text": after_record.text,
        "bytes": after_record.nbytes,
    }
    home_context.cleanup()
    return {"file": "memory_lifecycle.json",
            "before": before, "after": after, "identical": before == after}


def verdicts(result: dict[str, Any]) -> list[tuple[str, bool, str]]:
    levels = result["decay"]["levels"]
    bytes_ = [row["bytes"] for row in levels]
    checks = [
        ("bytes strictly shrink per level", all(b < a for a, b in zip(bytes_, bytes_[1:])),
         " -> ".join(str(b) for b in bytes_)),
        ("fidelity < 1 at every degraded level",
         all(row["fidelity"] < 1.0 for row in levels[1:]),
         " -> ".join(f"{row['fidelity']:.3f}" for row in levels)),
        ("floor still names the event",
         result["decay"]["final_level"] == "residue"
         and result["decay"]["levels"][-1]["text"].startswith(SUBJECT),
         result["decay"]["final_text"]),
        ("rehearsal leaves a fuller memory",
         result["twins"]["rehearsed"]["effective_age"] <= result["twins"]["unrehearsed"]["effective_age"],
         f"{result['twins']['rehearsed']['level']} vs {result['twins']['unrehearsed']['level']}"),
        ("second recall slows decay more",
         (result["spacing"]["age_ratio"] or 1.0) < 1.0,
         f"ratio {result['spacing']['age_ratio']}"),
        ("force-recall is never lossless",
         all(row["fidelity"] < 1.0 for row in result["force"]["attempts"]),
         " -> ".join(f"{row['fidelity']:.3f}" for row in result["force"]["attempts"])),
        ("force-recall costs more each time",
         all(b["cost"] > a["cost"] for a, b in zip(result["force"]["attempts"],
                                                  result["force"]["attempts"][1:])),
         " -> ".join(str(row["cost"]) for row in result["force"]["attempts"])),
        ("force-recall returns less each time",
         all(b["fidelity"] <= a["fidelity"] for a, b in zip(result["force"]["attempts"],
                                                           result["force"]["attempts"][1:])),
         " -> ".join(f"{row['fidelity']:.3f}" for row in result["force"]["attempts"])),
        ("restart keeps level and clock", result["restart"]["identical"],
         f"{result['restart']['before']['level']} @ tick {result['restart']['before']['tick']}"),
    ]
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure the memory lifecycle.")
    parser.add_argument("--json", default=None, help="write the measurements here")
    parser.add_argument("--ticks", type=int, default=400, help="decay walk length")
    args = parser.parse_args(argv)

    result = {
        "thresholds": list(DEFAULT_THRESHOLDS),
        "decay": decay_table(args.ticks),
        "twins": twins(),
        "spacing": spacing(),
        "force": force(),
        "restart": restart(),
    }

    print("--- levels ---")
    print(f"{'level':<9} {'tick':>5} {'eff.age':>8} {'bytes':>6} {'fidelity':>9}  text")
    for row in result["decay"]["levels"]:
        print(f"{row['level']:<9} {row['at_tick']:>5} {row['effective_age']:>8.2f} "
              f"{row['bytes']:>6} {row['fidelity']:>9.3f}  {row['text']}")
    print(f"original  {result['decay']['original_bytes']:>29} bytes  "
          f"{result['decay']['original']!r}")

    twin = result["twins"]
    print("\n--- twins (same record, one rehearsed) ---")
    for label in ("unrehearsed", "rehearsed"):
        row = twin[label]
        print(f"{label:<10} level={row['level']:<8} bytes={row['bytes']:<3} "
              f"eff.age={row['effective_age']:<7} rehearsals={row['rehearsals']:<3} {row['text']!r}")

    print("\n--- spacing ---")
    print(f"40 ticks after 1st recall: effective age {result['spacing']['first_interval']['effective_age']}")
    print(f"40 ticks after 2nd recall: effective age {result['spacing']['second_interval']['effective_age']}")

    print("\n--- force recall (stored as residue) ---")
    for row in result["force"]["attempts"]:
        print(f"attempt {row['attempt']}: cost {row['cost']:.1f} (effort {row['effort_before']:.1f} -> "
              f"{row['effort_left']:.1f}), fidelity {row['fidelity']:.3f}, "
              f"level {row['level']}, {row['content']!r}")

    print("\n--- restart ---")
    print(f"before: {result['restart']['before']}")
    print(f"after:  {result['restart']['after']}")

    print("\n--- checks ---")
    failures = 0
    for name, ok, detail in verdicts(result):
        print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}")
        failures += 0 if ok else 1

    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2, ensure_ascii=False),
                                   encoding="utf-8")
        print(f"\nwrote {args.json}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
