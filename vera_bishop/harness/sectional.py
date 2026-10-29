"""Harness — sectional runs.

Run one branch, one volume or one track instead of everything, over
``unittest``'s loader with a name filter. No new test framework: the point is to
run a slice of the suite that already exists, and to say exactly how many tests
that slice contained.
"""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "vera_bishop" / "tests"


def _flatten(suite: unittest.TestSuite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def suite(pattern: str = "", start: str | Path | None = None, package: str = "vera_bishop") -> unittest.TestSuite:
    """Tests whose id contains ``pattern``. Empty pattern means all of them."""
    loader = unittest.TestLoader()
    directory = Path(start) if start else TESTS
    discovered = loader.discover(str(directory), top_level_dir=str(ROOT))
    if not pattern:
        return discovered
    filtered = unittest.TestSuite()
    for test in _flatten(discovered):
        if pattern.lower() in test.id().lower():
            filtered.addTest(test)
    return filtered


def count(suite_: unittest.TestSuite) -> int:
    return sum(1 for _ in _flatten(suite_))


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="run one section of the suite")
    parser.add_argument("--pattern", default="", help="substring of a test id, e.g. 'memory'")
    parser.add_argument("--start", help="directory to discover from")
    parser.add_argument("--list", action="store_true", help="list the selected ids instead of running")
    options = parser.parse_args(argv)

    selected = suite(options.pattern, options.start)
    total = count(selected)
    if options.list:
        for test in _flatten(selected):
            print(test.id())
        print(f"\n{total} test(s) match {options.pattern!r}")
        return 0
    if not total:
        print(f"no tests match {options.pattern!r}")
        return 1
    print(f"section {options.pattern!r}: {total} test(s)")
    result = unittest.TextTestRunner(verbosity=1).run(selected)
    return 0 if result.wasSuccessful() else 1
