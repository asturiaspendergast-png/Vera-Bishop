"""The diagnostics toolkit: tags, logs, statistics and redundancy.

Each test names the failure it prevents rather than the function it calls — a
test that only proves a function returns something proves nothing about whether
the number is right.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from vera_bishop.harness import log, redundancy, sectional, stats, tags
from vera_bishop.harness.__main__ import _redundancy as redundancy_module_main


class TagTests(unittest.TestCase):
    def test_six_tags_and_nothing_else(self) -> None:
        self.assertEqual(len(tags.TAGS), 6)
        self.assertIn("E-CONTRACT", tags.TAGS)

    def test_unknown_tag_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            tags.Diagnostic("E-WHATEVER", "message")

    def test_diagnostic_str_names_tag_line_and_subject(self) -> None:
        diagnostic = tags.Diagnostic(tags.Tag.CONTRACT, "citation does not resolve", line=212, subject="MATH-L4-01-03")
        self.assertEqual(str(diagnostic), "E-CONTRACT line 212 [MATH-L4-01-03]: citation does not resolve")


class LogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory(prefix="vera-logs-")
        self.root = Path(self.directory.name)

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_record_is_one_json_line_and_reads_back(self) -> None:
        entry = log.record("E-IO", "catalog_map.py", "missing basis", line=17, subject="SCI-L1-01-01", root=self.root)
        path = log.log_path("catalog_map.py", root=self.root)
        lines = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0]), entry)
        self.assertEqual(log.read(root=self.root), [entry])

    def test_long_message_is_clipped_not_dumped(self) -> None:
        entry = log.record("E-PARSE", "x.py", "y" * 5000, root=self.root)
        self.assertLessEqual(len(entry["message"]), log.MAX_MESSAGE)
        self.assertTrue(entry["message"].endswith("…"))

    def test_tail_returns_the_last_records(self) -> None:
        for index in range(4):
            log.record("E-BUDGET", "probe.py", f"limit {index}", root=self.root)
        self.assertEqual([entry["message"] for entry in log.tail(2, root=self.root)], ["limit 2", "limit 3"])

    def test_diagnostic_keeps_its_line(self) -> None:
        diagnostic = tags.Diagnostic(tags.Tag.DRIFT, "stale census", line=44)
        entry = log.record_diagnostic(diagnostic, "docs.py", root=self.root)
        self.assertEqual(entry["line"], 44)
        self.assertEqual(entry["subject"], None)


class StatsTests(unittest.TestCase):
    def test_median_of_even_count_is_interpolated(self) -> None:
        self.assertEqual(stats.summarise([1, 2, 3, 4]).median, 2.5)

    def test_five_numbers_and_the_ratio(self) -> None:
        summary = stats.summarise([1, 2, 3, 4, 100])
        self.assertEqual((summary.minimum, summary.p25, summary.median, summary.p75, summary.maximum), (1, 2, 3, 4, 100))
        self.assertEqual(summary.ratio, 100 / 3)

    def test_outliers_are_outside_the_band_and_keep_their_index(self) -> None:
        values = [10, 11, 9, 10, 200]
        found = stats.outliers(values)
        self.assertEqual(found, [(4, 200.0)])
        self.assertEqual(stats.summarise(values).band(), (5.0, 20.0))

    def test_empty_input_is_an_error_not_a_zero(self) -> None:
        with self.assertRaises(ValueError):
            stats.summarise([])
        self.assertEqual(stats.outliers([]), [])


class RedundancyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory(prefix="vera-redundancy-")
        self.root = Path(self.directory.name)

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_identical_bytes_are_one_group(self) -> None:
        (self.root / "a.py").write_text("x = 1\n", encoding="utf-8")
        (self.root / "b.py").write_text("x = 1\n", encoding="utf-8")
        (self.root / "c.py").write_text("x = 2\n", encoding="utf-8")
        groups = redundancy.byte_groups(redundancy.walk(self.root))
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0].paths), 2)

    def test_same_body_under_different_names_is_found(self) -> None:
        (self.root / "one.py").write_text(
            "def alpha(items):\n    total = 0\n    for item in items:\n        total += item\n    return total\n",
            encoding="utf-8",
        )
        (self.root / "two.py").write_text(
            "def beta(values):\n    count = 0\n    for value in values:\n        count += value\n    return count\n",
            encoding="utf-8",
        )
        groups = redundancy.function_groups(redundancy.walk(self.root))
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0].sites), 2)

    def test_short_functions_are_not_reported(self) -> None:
        (self.root / "one.py").write_text("def a():\n    return 1\n", encoding="utf-8")
        (self.root / "two.py").write_text("def b():\n    return 2\n", encoding="utf-8")
        self.assertEqual(redundancy.function_groups(redundancy.walk(self.root)), [])


class BaselineTests(unittest.TestCase):
    """A gate is only a gate if it fails: these prove the failure path."""

    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory(prefix="vera-baseline-")
        self.root = Path(self.directory.name)
        (self.root / "one.py").write_text(
            "def alpha(items):\n    total = 0\n    for item in items:\n        total += item\n    return total\n",
            encoding="utf-8",
        )
        (self.root / "two.py").write_text(
            "def beta(values):\n    count = 0\n    for value in values:\n        count += value\n    return count\n",
            encoding="utf-8",
        )
        self.groups = redundancy.function_groups(redundancy.walk(self.root))
        self.baseline = self.root / "baseline.json"

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_an_unrecorded_shape_is_new(self) -> None:
        report = redundancy.compare(self.groups, {"groups": []})
        self.assertEqual(len(report["new"]), 1)
        self.assertEqual(report["known"], 0)

    def test_a_recorded_shape_is_accepted(self) -> None:
        redundancy.write_baseline(self.groups, self.baseline)
        report = redundancy.compare(self.groups, redundancy.load_baseline(self.baseline))
        self.assertEqual(report["new"], [])
        self.assertEqual(report["gone"], [])
        self.assertEqual(report["known"], 1)

    def test_a_vanished_shape_is_stale_not_new(self) -> None:
        redundancy.write_baseline(self.groups, self.baseline)
        payload = redundancy.load_baseline(self.baseline)
        payload["groups"].append({"key": "0" * 16, "label": "gone", "statements": 4, "sites": 2})
        report = redundancy.compare([], payload)
        self.assertEqual(report["new"], [])
        self.assertEqual(len(report["gone"]), 2)

    def test_site_counts_are_not_part_of_identity(self) -> None:
        redundancy.write_baseline(self.groups, self.baseline)
        payload = redundancy.load_baseline(self.baseline)
        payload["groups"][0]["sites"] = 99
        self.assertEqual(redundancy.compare(self.groups, payload)["new"], [])

    def test_the_check_exits_one_when_the_baseline_is_absent(self) -> None:
        self.assertEqual(
            redundancy_module_main(
                ["--root", str(self.root), "--check", "--baseline", str(self.root / "absent.json")]
            ),
            1,
        )

    def test_the_check_exits_zero_against_a_recorded_baseline(self) -> None:
        redundancy.write_baseline(self.groups, self.baseline)
        self.assertEqual(
            redundancy_module_main(
                ["--root", str(self.root), "--check", "--baseline", str(self.baseline)]
            ),
            0,
        )


class SectionalTests(unittest.TestCase):
    def test_a_pattern_selects_a_strict_subset(self) -> None:
        selected = sectional.suite("memory")
        everything = sectional.suite("")
        self.assertGreater(sectional.count(selected), 0)
        self.assertLess(sectional.count(selected), sectional.count(everything))
        self.assertTrue(all("memory" in test.id().lower() for test in sectional._flatten(selected)))

    def test_no_match_is_a_failure_not_a_pass(self) -> None:
        self.assertEqual(sectional.count(sectional.suite("zzz-no-such-test")), 0)
        self.assertEqual(sectional.main(["--pattern", "zzz-no-such-test"]), 1)


if __name__ == "__main__":
    unittest.main()
