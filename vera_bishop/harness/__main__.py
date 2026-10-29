"""Harness CLI — the four things worth typing.

    python -m vera_bishop.harness stats --root vera_bishop
    python -m vera_bishop.harness redundancy --root vera_bishop
    python -m vera_bishop.harness sectional --pattern memory
    python -m vera_bishop.harness tail --count 10

Every subcommand reports; none of them writes to the tree, and the only write
any of them can cause is a log record.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import log, redundancy, sectional, stats


def _stats(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="harness stats", description="describe a metric by median and range")
    parser.add_argument("--root", default="vera_bishop", help="directory to measure")
    parser.add_argument("--suffix", default=".py", help="file suffix to measure (default .py)")
    parser.add_argument("--show", type=int, default=5, help="how many outliers to name")
    options = parser.parse_args(argv)

    files = redundancy.walk(options.root, (options.suffix,))
    if not files:
        print(f"no {options.suffix} files under {options.root}")
        return 1
    sizes = [path.stat().st_size for path in files]
    summary = stats.summarise(sizes)
    low, high = summary.band()
    print(f"{len(files)} {options.suffix} files under {options.root}")
    print(
        f"  min {summary.minimum:.0f}  p25 {summary.p25:.0f}  median {summary.median:.0f}"
        f"  p75 {summary.p75:.0f}  max {summary.maximum:.0f}  bytes"
    )
    print(f"  ratio max/median {summary.ratio:.2f}   band [{low:.0f}, {high:.0f}]")
    outside = stats.outliers(sizes)
    print(f"  outside the band: {len(outside)}")
    for index, value in sorted(outside, key=lambda pair: -pair[1])[: options.show]:
        print(f"    {files[index]}  {value:.0f} bytes")
    return 0


def _redundancy(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="harness redundancy", description="byte and structure duplicates")
    parser.add_argument("--root", default="vera_bishop")
    parser.add_argument("--show", type=int, default=5)
    parser.add_argument("--check", action="store_true", help="fail when a shape is not in the baseline")
    parser.add_argument("--write-baseline", action="store_true", help="record the current shapes as accepted")
    parser.add_argument("--baseline", help="baseline file (default <root>/harness/redundancy_baseline.json)")
    options = parser.parse_args(argv)

    files = redundancy.walk(options.root)
    bytes_found = redundancy.byte_groups(files)
    bodies = redundancy.function_groups(files)
    print(f"scanned {len(files)} python files under {options.root}")
    print(f"  identical files: {len(bytes_found)} group(s)")
    for group in bytes_found[: options.show]:
        print(f"    {group.digest[:12]} {group.size} bytes × {len(group.paths)}")
        for path in group.paths:
            print(f"      {path}")
    print(f"  identical function shapes: {len(bodies)} group(s)")
    for group in bodies[: options.show]:
        print(f"    {group.statements} statements × {len(group.sites)} sites — {group.label}")
        for site in group.sites:
            print(f"      {site}")

    target = Path(options.baseline) if options.baseline else redundancy.baseline_path(options.root)
    if options.write_baseline:
        redundancy.write_baseline(bodies, target)
        print(f"  baseline written: {target} ({len(bodies)} accepted shape(s))")
        return 0
    if options.check:
        if not target.is_file():
            print(f"  no baseline at {target}; record one with --write-baseline")
            return 1
        report = redundancy.compare(bodies, redundancy.load_baseline(target))
        print(
            f"  gate: {len(bodies)} current, {report['known']} accepted, "
            f"{len(report['new'])} new, {len(report['gone'])} stale"
        )
        for group in report["new"]:
            print(f"    NEW {group.statements} statements × {len(group.sites)} sites — {group.label}")
            for site in group.sites:
                print(f"      {site}")
        for entry in report["gone"]:
            print(f"    STALE {entry.get('key')} {entry.get('label')} — remove it from the baseline")
        return 0 if not report["new"] else 1
    return 0


def _sectional(argv: list[str]) -> int:
    return sectional.main(argv)


def _tail(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="harness tail", description="the last log records")
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--root", default=".")
    options = parser.parse_args(argv)
    entries = log.tail(options.count, root=options.root)
    if not entries:
        print("no records for today")
        return 0
    for entry in entries:
        where = f" line {entry['line']}" if entry.get("line") else ""
        subject = f" [{entry['subject']}]" if entry.get("subject") else ""
        print(f"{entry.get('ts', '?')} {entry.get('tag', '?')} {entry.get('script', '?')}{where}{subject}: {entry.get('message', '')}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m vera_bishop.harness", description="the diagnostics toolkit")
    parser.add_argument("command", choices=("stats", "redundancy", "sectional", "tail"))
    options, rest = parser.parse_known_args(argv)
    handlers = {
        "stats": _stats,
        "redundancy": _redundancy,
        "sectional": _sectional,
        "tail": _tail,
    }
    return handlers[options.command](rest)


if __name__ == "__main__":
    sys.exit(main())
