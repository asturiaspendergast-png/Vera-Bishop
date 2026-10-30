"""Tests — the durable QAZ corpus and the tool that rebuilds it.

The corpus is disposable state, so these tests are about the *declaration*: the
default home must be durable, a missing corpus must fail the check, a missing
declared source must fail closed, and a declared marker that is absent must be
named. The last test runs the check against the real durable corpus and skips
with a reason when it has not been built yet — it never passes silently.
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from vera_bishop.tools import corpus


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class CorpusHomeTest(unittest.TestCase):
    """A throwaway corpus home for tests that inscribe real records."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "corpus"


class DurableHomeTest(unittest.TestCase):
    def test_the_declared_sources_exclude_build_output(self):
        academy = {source.label: source for source in corpus.sources()}["qaz_academy"]
        self.assertIn("data/academy.json", academy.exclude)
        self.assertIn("site/index.html", academy.exclude)

    def test_the_default_home_is_not_under_tmp(self):
        self.assertNotIn(Path("/tmp"), corpus.DEFAULT_HOME.parents)
        self.assertTrue(corpus.is_durable(corpus.DEFAULT_HOME))

    def test_tmp_is_not_durable(self):
        self.assertFalse(corpus.is_durable(Path("/tmp/qaz_codex_full")))

    def test_an_explicit_path_wins_over_the_default(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            self.assertEqual(corpus.home_path("/var/tmp/x"), Path("/var/tmp/x"))

    def test_the_environment_override_is_read(self):
        with mock.patch.dict(os.environ, {corpus.HOME_ENV: "/srv/vera-corpus"}, clear=False):
            self.assertEqual(corpus.home_path(), Path("/srv/vera-corpus"))


class MissingCorpusTest(unittest.TestCase):
    def test_an_absent_corpus_fails_with_a_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = corpus.check(Path(tmp) / "absent")
            self.assertFalse(report.ok)
            self.assertEqual(report.records, 0)
            self.assertTrue(any("no records" in reason for reason in report.reasons))
            self.assertEqual(len(report.missing_markers), len(corpus.DEFAULT_MARKERS))

    def test_a_missing_marker_is_named_with_its_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "corpus"
            report = corpus.check(
                home,
                markers=(corpus.Marker("file:nowhere.md", corpus.ACADEMY_SCOPE, 3, "fixture"),),
            )
            # A corpus with no records reports both the reason and the marker.
            self.assertIn("0 of 3 records", "\n".join(report.missing_markers))


class RebuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source_dir = self.root / "lesson_pack"
        _write(self.source_dir, "LANG-L0-01-01.md", "# Lesson one\nA short text.\n")
        _write(self.source_dir, "MATH-L0-01-01.md", "# Lesson two\nAnother short text.\n")
        self.source = corpus.Source(
            label="fixture", path=self.source_dir, scope=corpus.ACADEMY_SCOPE, expected_files=2,
        )

    def test_rebuild_ingests_the_declared_source_and_the_check_passes(self):
        home = self.root / "corpus"
        results, report = corpus.rebuild((self.source,), home=home)
        self.assertEqual([result.status for result in results], ["ingested"])
        self.assertEqual(results[0].discovered, 2)
        self.assertEqual(results[0].failed, 0)
        self.assertEqual(report.records, 2)
        # The real markers belong to the real corpus; a fixture has its own.
        marker = corpus.Marker("file:lesson_pack/LANG-L0-01-01.md", corpus.ACADEMY_SCOPE, 1, "fixture")
        self.assertTrue(corpus.check(home, markers=(marker,)).ok)

    def test_rebuild_fails_closed_when_a_declared_source_is_absent(self):
        absent = corpus.Source(
            label="gone", path=self.root / "not-here", scope=corpus.ACADEMY_SCOPE, expected_files=10,
        )
        results, report = corpus.rebuild((absent,), home=self.root / "corpus")
        self.assertEqual(results[0].status, "missing")
        self.assertIn("not in this checkout", results[0].error)
        self.assertFalse(report.ok)

    def test_rebuild_honours_the_sources_declared_exclusions(self):
        _write(self.source_dir, "data/academy.json", '{"generated": true}')
        _write(self.source_dir, "site/index.html", "<p>generated</p>")
        excluded = corpus.Source(
            label="fixture", path=self.source_dir, scope=corpus.ACADEMY_SCOPE,
            expected_files=2, exclude=("data/academy.json", "site/"),
        )

        home = self.root / "corpus"
        results, report = corpus.rebuild((excluded,), home=home)
        self.assertEqual(results[0].status, "ingested")
        self.assertEqual(results[0].discovered, 2)
        self.assertEqual(report.records, 2)
        self.assertTrue(corpus.check(home, markers=()).ok)

    def test_rebuild_is_idempotent(self):
        home = self.root / "corpus"
        corpus.rebuild((self.source,), home=home)
        results, report = corpus.rebuild((self.source,), home=home)
        self.assertEqual(results[0].created, 0)
        self.assertEqual(results[0].unchanged, 2)
        self.assertEqual(report.records, 2, "a second rebuild must not duplicate records")

    def test_dry_run_writes_nothing(self):
        home = self.root / "corpus"
        results, _ = corpus.rebuild((self.source,), home=home, dry_run=True)
        self.assertEqual(results[0].status, "dry-run")
        self.assertFalse(home.exists())

    def test_the_cli_exits_two_when_a_source_is_absent(self):
        with mock.patch.object(corpus, "sources", return_value=(corpus.Source(
            label="gone", path=self.root / "not-here", scope=corpus.ACADEMY_SCOPE, expected_files=1,
        ),)):
            code = corpus.main(["--rebuild", "--home", str(self.root / "corpus"), "--json"])
        self.assertEqual(code, 2)


class CostTest(CorpusHomeTest):
    """The corpus is measured, and a vacuum never buys space with history."""

    def _record(self, source: str, text: str, *, parts: int = 0) -> str:
        from vera_bishop.branches.memory.codex_bridge import CodexBridge

        bridge = CodexBridge(self.home, scope=corpus.ACADEMY_SCOPE)
        result = bridge.service.inscribe_memory(
            content=text,
            source=source,
            scope=corpus.ACADEMY_SCOPE,
            metadata={"parts": parts} if parts else {},
        )
        return result["record"]["memory_id"]

    def _supersede(self, newer: str, older: str) -> None:
        from vera_bishop.branches.memory.codex_bridge import CodexBridge

        bridge = CodexBridge(self.home, scope=corpus.ACADEMY_SCOPE)
        bridge.service.link_memories(
            memory_id=newer, related_id=older, relation="supersedes"
        )

    def test_cost_separates_live_content_from_history(self):
        older = self._record("file:pack/old.txt", "x" * 400)
        newer = self._record("file:pack/new.txt", "y" * 100)
        self._supersede(newer, older)

        measured = corpus.cost(self.home)
        self.assertEqual(measured.records, 2)
        self.assertEqual(measured.superseded_records, 1)
        self.assertEqual(measured.superseded_bytes, 400)
        self.assertEqual(measured.content_bytes, 500)
        self.assertGreaterEqual(measured.file_bytes, measured.content_bytes)
        self.assertGreaterEqual(measured.free_bytes, 0)
        self.assertAlmostEqual(measured.history_share, 0.8)

    def test_cost_attributes_bytes_to_the_parent_file(self):
        self._record("file:pack/big.txt#part-0001-of-0002", "a" * 300, parts=2)
        self._record("file:pack/big.txt#part-0002-of-0002", "b" * 300, parts=2)
        older = self._record("file:pack/old.txt", "x" * 50)
        newer = self._record("file:pack/new.txt", "y" * 10)
        self._supersede(newer, older)

        measured = corpus.cost(self.home)
        self.assertEqual(measured.families[0].parent, "file:pack/big.txt")
        self.assertEqual(measured.families[0].records, 2)
        self.assertEqual(measured.families[0].bytes, 600)
        self.assertEqual(measured.families[0].history_records, 0)
        by_parent = {family.parent: family for family in measured.families}
        self.assertEqual(by_parent["file:pack/old.txt"].history_bytes, 50)

    def test_compaction_keeps_every_record_including_history(self):
        older = self._record("file:pack/old.txt", "x" * 400)
        newer = self._record("file:pack/new.txt", "y" * 100)
        self._supersede(newer, older)

        result = corpus.compact(self.home)
        self.assertTrue(result.applied, result.reason)
        self.assertGreaterEqual(result.reclaimed_bytes, 0)
        self.assertIsNotNone(result.after)
        self.assertEqual(result.after.records, 2)
        self.assertEqual(result.after.superseded_records, 1)
        self.assertTrue(corpus.check(self.home, markers=()).ok)

    def test_compaction_refuses_a_corpus_that_fails_its_check(self):
        self._record("file:pack/big.txt#part-0001-of-0002", "a" * 100, parts=2)
        self._record("file:pack/big.txt#part-0001-of-0003", "b" * 100, parts=3)
        before = corpus.cost(self.home)

        result = corpus.compact(self.home)
        self.assertFalse(result.applied)
        self.assertIn("does not pass", result.reason)
        self.assertEqual(corpus.cost(self.home).records, before.records)


class RetentionTest(CorpusHomeTest):
    """One predecessor is kept by policy, and pruning is explicit."""

    def _corpus(self, path: Path) -> None:
        from vera_bishop.branches.memory.codex_bridge import CodexBridge

        bridge = CodexBridge(path, scope=corpus.ACADEMY_SCOPE)
        bridge.service.inscribe_memory(
            content=f"{path.name} body",
            source=f"file:{path.name}/lesson.md",
            scope=corpus.ACADEMY_SCOPE,
            metadata={},
        )

    def _two_archives(self) -> tuple[Path, Path]:
        base = Path(self.tmp.name)
        newer, older = base / "corpus.prev", base / "corpus.prev.2"
        self._corpus(newer)
        self._corpus(older)
        os.utime(newer, (1_000_000, 1_000_000))
        os.utime(older, (900_000, 900_000))
        return newer, older

    def test_retention_separates_the_kept_generation_from_the_prunable_one(self):
        self._corpus(self.home)
        newer, older = self._two_archives()

        measured = corpus.retention(self.home)
        self.assertTrue(measured.active_ok)
        self.assertEqual(measured.active_records, 1)
        self.assertEqual(measured.prunable, (str(older),))
        kept = [item.path for item in measured.retained if item.kept]
        self.assertEqual(kept, [str(newer)])
        self.assertEqual([item.records for item in measured.retained], [1, 1])

    def test_prune_removes_only_the_generation_beyond_the_policy(self):
        self._corpus(self.home)
        newer, older = self._two_archives()

        measured = corpus.prune(self.home)
        self.assertEqual(measured.removed, (str(older),))
        self.assertFalse(older.exists())
        self.assertTrue(newer.exists())
        self.assertTrue(self.home.exists())
        self.assertTrue(corpus.check(self.home, markers=()).ok)

    def test_prune_refuses_while_the_active_corpus_is_broken(self):
        base = Path(self.tmp.name)
        archive = base / "corpus.prev"
        self._corpus(archive)

        measured = corpus.prune(self.home)
        self.assertIn("does not pass", measured.reason)
        self.assertEqual(measured.removed, ())
        self.assertTrue(archive.exists())


class GenerationTest(CorpusHomeTest):
    """Two readable generations of one file are an ambiguity, not history."""

    def _record(self, source: str, parts: int) -> str:
        from vera_bishop.branches.memory.codex_bridge import CodexBridge

        bridge = CodexBridge(self.home, scope=corpus.ACADEMY_SCOPE)
        result = bridge.service.inscribe_memory(
            content=f"{source} body",
            source=source,
            scope=corpus.ACADEMY_SCOPE,
            metadata={"part": 1, "parts": parts},
        )
        return result["record"]["memory_id"]

    def test_two_current_generations_of_one_file_are_reported(self):
        self._record("file:pack/big.txt#part-0001-of-0002", 2)
        self._record("file:pack/big.txt#part-0001-of-0003", 3)

        report = corpus.check(self.home, markers=())
        self.assertFalse(report.ok)
        joined = "\n".join(report.reasons)
        self.assertIn("2 current generations", joined)
        self.assertIn("file:pack/big.txt", joined)
        self.assertIn("rebuild", joined)

    def test_superseding_the_older_generation_clears_the_report(self):
        older = self._record("file:pack/big.txt#part-0001-of-0002", 2)
        newer = self._record("file:pack/big.txt#part-0001-of-0003", 3)

        from vera_bishop.branches.memory.codex_bridge import CodexBridge

        bridge = CodexBridge(self.home, scope=corpus.ACADEMY_SCOPE)
        bridge.service.link_memories(
            memory_id=newer, related_id=older, relation="supersedes"
        )

        report = corpus.check(self.home, markers=())
        self.assertTrue(report.ok, report.reasons)

    def test_parts_of_one_generation_are_not_mistaken_for_two(self):
        self._record("file:pack/big.txt#part-0001-of-0003", 3)
        self._record("file:pack/big.txt#part-0002-of-0003", 3)

        report = corpus.check(self.home, markers=())
        self.assertTrue(report.ok, report.reasons)


class RealCorpusTest(unittest.TestCase):
    def test_the_durable_corpus_satisfies_every_marker(self):
        report = corpus.check()
        if report.records == 0:
            self.skipTest(f"no durable corpus yet at {corpus.DEFAULT_HOME}; run "
                          "python -m vera_bishop.tools.corpus --rebuild")
        self.assertTrue(
            report.ok,
            "the durable corpus is incomplete:\n"
            + "\n".join(report.missing_markers + report.reasons)
            + f"\nrun: python -m vera_bishop.tools.corpus --rebuild",
        )
        self.assertTrue(report.durable, f"{report.home} is not a durable location")
        self.assertGreaterEqual(report.records, 800)


if __name__ == "__main__":
    unittest.main()
