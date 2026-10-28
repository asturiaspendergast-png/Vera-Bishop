"""Tools — measure the tick's atomic commit.

Before 5.2.16 a tick wrote its stores one file at a time: causal evidence, then
the body, then the lifecycle, reinforcement, adaptation, association,
contradictions, consolidation, intentions. Each rename was atomic; the set was
not. A crash between the body and the lifecycle left a body at tick N and
memory records at N-1, and the tick's memories were gone even though the body
said the tick had happened.

This probe measures the replacement, on a real home and a real loop:

* **steady** — a normal tick stages every store, applies them, and clears the
  journal;
* **crash** — the apply is cut between ``body.json`` and
  ``memory_lifecycle.json``, which is exactly the old lost-tick window; the
  journal is on disk and the files disagree;
* **recover** — ``vera_bishop.build`` replays the journal before opening any
  store, so every file lands on the committed tick and that tick's life records
  are present;
* **replay** — the same journal applied a second time is byte-identical, which
  is what makes recovery safe to repeat;
* **boundary** — the Codex is deliberately not journaled: it is a live SQLite
  database with its own transactions.

Usage:
    python -m vera_bishop.tools.tick_commit_probe
    python -m vera_bishop.tools.tick_commit_probe --json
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
from vera_bishop.trunk.commit import TickJournal


def _json_files(home: str | Path) -> dict[str, str]:
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(Path(home).glob("*.json"))
            if path.name != "tick.json"}


def _tick_of(home: str | Path, name: str, key: str) -> Any:
    path = Path(home) / name
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8")).get(key)


def _records_at(home: str | Path, tick: int) -> int:
    path = Path(home) / "memory_lifecycle.json"
    if not path.is_file():
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    records = data.get("records", ())
    if isinstance(records, dict):
        records = list(records.values())
    return sum(1 for record in records if int(record.get("written_tick", -1)) == tick)


def steady_scenario() -> dict[str, Any]:
    home = tempfile.mkdtemp(prefix="vera-commit-steady-")
    try:
        vera = build(home)
        vera.run(3)
        return {
            "ticks": vera.tick_count,
            "journal": vera.journal.last.to_dict(),
            "body_tick": _tick_of(home, "body.json", "tick"),
            "memory_tick": _tick_of(home, "memory_lifecycle.json", "tick"),
            "intentions_tick": _tick_of(home, "intentions.json", "last_tick"),
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def crash_scenario() -> dict[str, Any]:
    home = tempfile.mkdtemp(prefix="vera-commit-crash-")
    try:
        vera = build(home)
        vera.run(10)
        settled = vera.tick_count
        real_apply = vera.journal.apply

        def cut_short(*, before_write=None):
            def interrupt(name: str) -> None:
                if name == "memory_lifecycle.json":
                    raise IOError("simulated power cut between body and memory")
            return real_apply(before_write=interrupt)

        vera.journal.apply = cut_short
        crashed = False
        try:
            vera.tick()
        except IOError:
            crashed = True
        staged = vera.tick_count

        journal = TickJournal(home)
        pending = journal.read()
        mixed = {
            "body": _tick_of(home, "body.json", "tick"),
            "memory": _tick_of(home, "memory_lifecycle.json", "tick"),
            "intentions": _tick_of(home, "intentions.json", "last_tick"),
            "memory_records_at_staged_tick": _records_at(home, staged),
            "journal_entries": len(pending.get("entries", {})),
            "journal_tick": pending.get("tick"),
        }
        again = build(home)
        recovery = again.journal.last.to_dict()
        aligned = {
            "body": _tick_of(home, "body.json", "tick"),
            "memory": _tick_of(home, "memory_lifecycle.json", "tick"),
            "intentions": _tick_of(home, "intentions.json", "last_tick"),
            "memory_records_at_staged_tick": _records_at(home, staged),
            "journal_present": (Path(home) / "tick.json").exists(),
            "resumed_tick": again.tick_count,
        }

        # Replay the exact same journal again and compare every byte.
        journal_text = json.dumps(pending, indent=1, sort_keys=True, ensure_ascii=False)
        (Path(home) / "tick.json").write_text(journal_text, encoding="utf-8")
        hashes_before_replay = _json_files(home)
        TickJournal(home).apply()
        hashes_after_replay = _json_files(home)

        return {
            "settled_tick": settled,
            "staged_tick": staged,
            "crashed": crashed,
            "mixed": mixed,
            "recovery": recovery,
            "aligned": aligned,
            "replay_identical": hashes_before_replay == hashes_after_replay,
            "journaled_stores": sorted(pending.get("entries", {})),
            "codex_journaled": "codex.sqlite3" in pending.get("entries", {}),
        }
    finally:
        shutil.rmtree(home, ignore_errors=True)


def run() -> dict[str, Any]:
    return {"steady": steady_scenario(), "crash": crash_scenario()}


def summarise(report: dict[str, Any]) -> None:
    steady = report["steady"]
    journal = steady["journal"]
    print(f"steady                {steady['ticks']} ticks, "
          f"{len(journal['entries'])} stores staged and applied, "
          f"cleared={journal['cleared']}")
    print(f"  store clocks        body={steady['body_tick']} "
          f"memory={steady['memory_tick']} intentions={steady['intentions_tick']}")

    crash = report["crash"]
    mixed = crash["mixed"]
    print(f"crash                 cut after body.json, before memory_lifecycle.json "
          f"(crashed={crash['crashed']})")
    print(f"  journal             tick {mixed['journal_tick']}, "
          f"{mixed['journal_entries']} entries, left in place")
    print(f"  mixed on disk       body={mixed['body']} memory={mixed['memory']} "
          f"intentions={mixed['intentions']}")
    print(f"  memory at tick {crash['staged_tick']}  "
          f"{mixed['memory_records_at_staged_tick']} records on disk "
          f"(this is the old lost-tick window)")

    recovery = crash["recovery"]
    aligned = crash["aligned"]
    print(f"recover               build() replayed {len(recovery['applied'])} stores, "
          f"ok={recovery['ok']}, cleared={recovery['cleared']}")
    print(f"  aligned             body={aligned['body']} memory={aligned['memory']} "
          f"intentions={aligned['intentions']} resumed={aligned['resumed_tick']}")
    print(f"  memory restored     tick {crash['staged_tick']}: "
          f"{aligned['memory_records_at_staged_tick']} records")
    print(f"  journal             present={aligned['journal_present']}")
    print(f"replay again          byte-identical={crash['replay_identical']}")
    print(f"journaled stores      {', '.join(crash['journaled_stores'])}")
    print(f"codex journaled       {crash['codex_journaled']} "
          "(live SQLite, its own transactions)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure the tick's atomic commit.")
    parser.add_argument("--json", action="store_true", help="print the raw report")
    args = parser.parse_args(argv)

    report = run()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    else:
        summarise(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
