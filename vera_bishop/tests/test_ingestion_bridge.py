"""Teaching her a folder: what is read, what is skipped, and what is never written."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import get_type_hints

from vera_bishop import build
from vera_bishop.branches.memory.codex_bridge import CodexBridge
from vera_bishop.tools.ingest import main as ingest_main
from vera_bishop.vendor.veracodex.ingestion import discover_text_files, ingest_text_file


class TestIngestion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.root = self.base / "corpus"
        self.root.mkdir()
        self.home = self.base / "codex"
        self.bridge = CodexBridge(self.home)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, relative: str, content: str, encoding: str = "utf-8") -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding=encoding)
        return path

    def test_text_and_html_are_stored_and_reingestion_is_idempotent(self):
        self.write("a.md", "# Alpha\nA lesson about fractions.")
        self.write("b.py", "print('beta')\n")
        self.write("c.html", "<p>gamma</p>\n")
        self.write("VERSION", "5.2.0\n")

        report = self.bridge.ingest_folder(self.root)
        self.assertEqual(report["created"], 4)
        self.assertEqual(report["unchanged"], 0)
        self.assertEqual(report["failed"], 0)
        self.assertEqual(report["files_discovered"], 4)
        self.assertEqual(report["records_after"] - report["records_before"], 4)
        self.assertEqual(report["bytes_stored"], sum(item["bytes"] for item in report["items"]))

        again = self.bridge.ingest_folder(self.root)
        self.assertEqual(again["created"], 0)
        self.assertEqual(again["unchanged"], 4)
        self.assertEqual(again["records_after"], report["records_after"])

    def test_unsafe_and_oversized_files_are_counted_not_silently_dropped(self):
        self.write("keep.md", "# keep")
        self.write("big.txt", "x" * 4000)
        self.write("empty.txt", "")
        self.write(".hidden.md", "hidden")
        self.write(".git/secret.md", "ignored")
        (self.root / "blob.bin").write_bytes(b"\x00\x01\x02")
        self.write("credentials.json", '{"token": "not read"}')

        report = self.bridge.ingest_folder(self.root, max_file_bytes=1024, max_total_bytes=4096)
        skipped = report["skipped_by_reason"]
        self.assertEqual(report["created"], 1)
        self.assertEqual(skipped.get("over_size_limit"), 1)
        self.assertEqual(skipped.get("empty_file"), 1)
        self.assertEqual(skipped.get("hidden_file"), 1)
        self.assertEqual(skipped.get("ignored_directory"), 1)
        self.assertEqual(skipped.get("unsupported_extension"), 1)
        self.assertEqual(skipped.get("sensitive_name"), 1)

    def test_declared_exclusions_are_counted_and_never_read(self):
        self.write("keep.md", "# keep")
        self.write("data/academy.json", '{"generated": true}')
        self.write("site/index.html", "<p>generated</p>")

        report = self.bridge.ingest_folder(
            self.root, exclude=("data/academy.json", "site/")
        )
        self.assertEqual(report["created"], 1)
        self.assertEqual(report["files_discovered"], 1)
        self.assertEqual(report["skipped_by_reason"].get("excluded"), 2)
        self.assertEqual(
            [item["source"] for item in report["items"]], ["file:corpus/keep.md"]
        )
        self.assertEqual(report["limits"]["exclude"], ["data/academy.json", "site/"])

    def test_total_budget_stops_a_long_run(self):
        self.write("a.txt", "a" * 90)
        self.write("b.txt", "b" * 90)

        report = self.bridge.ingest_folder(
            self.root, max_file_bytes=100, max_total_bytes=150
        )
        self.assertEqual(report["created"], 1)
        self.assertEqual(report["skipped_by_reason"].get("total_budget"), 1)
        self.assertEqual(report["files_discovered"], 2)

    def test_max_files_limit_counts_each_dropped_file(self):
        for index in range(5):
            self.write(f"{index}.md", f"# {index}")

        report = self.bridge.ingest_folder(self.root, max_files=2)
        self.assertEqual(report["files_discovered"], 2)
        self.assertEqual(report["skipped_by_reason"].get("max_files_limit"), 3)

    def test_total_budget_can_be_smaller_than_one_file_cap(self):
        self.write("a.txt", "a" * 200)

        report = self.bridge.ingest_folder(
            self.root, max_file_bytes=1000, max_total_bytes=100
        )
        self.assertEqual(report["created"], 0)
        self.assertEqual(report["skipped_by_reason"].get("total_budget"), 1)

    def test_dry_run_reports_but_writes_nothing(self):
        self.write("a.md", "# Alpha")
        self.write("b.md", "# Beta")

        before = int(self.bridge.service.status()["records"])
        report = self.bridge.ingest_folder(self.root, dry_run=True)
        after = int(self.bridge.service.status()["records"])

        self.assertEqual(report["created"], 0)
        self.assertEqual(report["would_ingest"], 2)
        self.assertEqual(before, after)
        self.assertTrue(all(item["status"] == "would_ingest" for item in report["items"]))

    def test_invalid_utf8_fails_the_file_without_stopping_the_folder(self):
        self.write("good.md", "# Good")
        (self.root / "bad.txt").write_bytes(b"valid prefix\n\xff\xfe")

        report = self.bridge.ingest_folder(self.root)
        self.assertEqual(report["created"], 1)
        self.assertEqual(report["failed"], 1)
        failed = [item for item in report["items"] if item["status"] == "failed"]
        self.assertEqual(len(failed), 1)
        self.assertEqual(failed[0]["error_type"], "ValidationError")

    def test_scope_isolation_is_real(self):
        self.write("alpha.md", "# Alpha\nA private lesson.")
        report = self.bridge.ingest_folder(self.root, scope="qaz-academy")
        self.assertEqual(report["scope"], "qaz-academy")

        self.assertEqual(self.bridge.recall("Alpha"), [])
        qaz = CodexBridge(self.home, scope="qaz-academy")
        self.assertTrue(qaz.recall("Alpha"))

    def test_item_order_is_deterministic(self):
        for name in ("c.md", "a.md", "b.md"):
            self.write(name, f"# {name}")

        first = self.bridge.ingest_folder(self.root)
        second = self.bridge.ingest_folder(self.root)
        sources = [item["source"] for item in first["items"]]
        self.assertEqual(sources, sorted(sources, key=str.casefold))
        self.assertEqual(sources, [item["source"] for item in second["items"]])

    def _large_text(self, size: int = 250_000) -> str:
        head = "HEADMARK " + "a" * 1000
        middle = "MIDMARK " + "b" * 1000
        tail = "TAILMARK " + "c" * 1000
        filler = "x" * max(0, size - len(head) - len(middle) - len(tail))
        half = len(filler) // 2
        return head + filler[:half] + middle + filler[half:] + tail

    def test_chunked_reads_a_file_over_one_record_cap(self):
        content = self._large_text()
        self.write("big.txt", content)

        report = self.bridge.ingest_folder(
            self.root,
            max_file_bytes=1000,
            max_total_bytes=1_000_000,
            chunk_over_cap=True,
            chunk_chars=100_000,
        )
        self.assertEqual(report["created"], 1)
        self.assertEqual(report["chunked_files"], 1)
        self.assertEqual(report["chunks_created"], 3)
        self.assertEqual(report["records_after"], 3)
        self.assertEqual(report["items"][0]["status"], "chunked")
        self.assertEqual(report["items"][0]["parts"], 3)

        parts = self.bridge.service.find_source_records(
            source="file:corpus/big.txt#part-0001-of-0003", scope="vera-bishop"
        )
        self.assertEqual(len(parts), 1)
        metadata = parts[0]["metadata"]
        self.assertEqual(metadata["part"], 1)
        self.assertEqual(metadata["parts"], 3)
        self.assertEqual(metadata["char_start"], 0)
        self.assertEqual(len(metadata["parent_sha256"]), 64)
        self.assertTrue(self.bridge.recall("TAILMARK", kind="source"))

        again = self.bridge.ingest_folder(
            self.root,
            max_file_bytes=1000,
            max_total_bytes=1_000_000,
            chunk_over_cap=True,
            chunk_chars=100_000,
        )
        self.assertEqual(again["created"], 0)
        self.assertEqual(again["chunks_unchanged"], 3)
        self.assertEqual(again["records_after"], 3)

    def test_a_changed_part_count_supersedes_the_older_generation(self):
        """A file that grows or shrinks must not orphan the parts it replaces.

        The part label carries the total (``#part-0001-of-0002``), so a change
        from two parts to three changes every label. Matching on the label alone
        left the whole previous generation readable, and one citation resolved
        to two records. This is the regression test for that.
        """
        content = self._large_text(120_000)
        self.write("big.txt", content)
        first = self.bridge.ingest_folder(
            self.root, max_file_bytes=1000, max_total_bytes=1_000_000,
            chunk_over_cap=True, chunk_chars=100_000,
        )
        self.assertEqual(first["items"][0]["parts"], 2)

        self.write("big.txt", content + "\nTAILMARK2 " + "z" * 500)
        second = self.bridge.ingest_folder(
            self.root, max_file_bytes=1000, max_total_bytes=1_000_000,
            chunk_over_cap=True, chunk_chars=60_000,
        )
        self.assertEqual(second["items"][0]["parts"], 3)
        self.assertGreaterEqual(second["items"][0]["superseded"], 2)

        all_parts = self.bridge.service.find_source_prefix_records(
            prefix="file:corpus/big.txt#part-", scope="vera-bishop"
        )
        current = [
            record.to_dict()
            for record in self.bridge.service._load_records(scope="vera-bishop")
        ]
        current_parts = [record for record in current if "#part-" in record["source"]]
        self.assertEqual(len(current_parts), 3)
        self.assertEqual(
            {record["metadata"]["parts"] for record in current_parts}, {3}
        )
        self.assertGreater(len(all_parts), len(current_parts), "history is kept, not deleted")
        self.assertTrue(self.bridge.recall("TAILMARK2", kind="source"))

    def test_chunking_is_opt_in(self):
        self.write("big.txt", self._large_text(2000))

        report = self.bridge.ingest_folder(self.root, max_file_bytes=1000)
        self.assertEqual(report["created"], 0)
        self.assertEqual(report["skipped_by_reason"].get("over_size_limit"), 1)
        self.assertEqual(report["records_after"], 0)

    def test_too_large_to_chunk_is_reported_by_name(self):
        self.write("big.txt", self._large_text(2000))

        report = self.bridge.ingest_folder(
            self.root,
            max_file_bytes=1000,
            max_total_bytes=1_000_000,
            chunk_over_cap=True,
            max_chunked_bytes=1500,
            chunk_chars=1000,
        )
        self.assertEqual(report["created"], 0)
        self.assertEqual(report["skipped_by_reason"].get("too_large_to_chunk"), 1)

    def test_chunked_nul_fails_before_any_part_is_written(self):
        payload = "a" * 1500 + "\x00" + "b" * 1000
        self.write("bad.txt", payload)

        report = self.bridge.ingest_folder(
            self.root,
            max_file_bytes=1000,
            max_total_bytes=1_000_000,
            chunk_over_cap=True,
            chunk_chars=1000,
        )
        self.assertEqual(report["created"], 0)
        self.assertEqual(report["failed"], 1)
        self.assertEqual(report["records_after"], 0)
        self.assertEqual(report["items"][0]["error_type"], "ValidationError")

    def test_chunked_dry_run_writes_nothing(self):
        self.write("big.txt", self._large_text(2000))

        report = self.bridge.ingest_folder(
            self.root,
            max_file_bytes=1000,
            max_total_bytes=1_000_000,
            chunk_over_cap=True,
            chunk_chars=1000,
            dry_run=True,
        )
        self.assertEqual(report["would_chunk"], 1)
        self.assertEqual(report["created"], 0)
        self.assertEqual(report["records_after"], 0)

    def test_the_loop_holds_the_same_port(self):
        self.write("alpha.md", "# Alpha\nReachable through build().")
        loop = build(str(self.home))
        self.assertTrue(hasattr(loop.memory, "ingest_folder"))

        report = loop.memory.ingest_folder(self.root)  # type: ignore[attr-defined]
        self.assertEqual(report["created"], 1)
        self.assertTrue(loop.memory.recall("Alpha"))

    def test_cli_returns_zero_and_json(self):
        self.write("alpha.md", "# Alpha")
        output = io.StringIO()
        with redirect_stdout(output):
            code = ingest_main([str(self.root), "--home", str(self.base / "cli-codex")])
        self.assertEqual(code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["created"], 1)
        self.assertEqual(payload["root"], "corpus")

    def test_cli_returns_one_when_a_file_fails(self):
        (self.root / "bad.txt").write_bytes(b"\xff\xfe")
        output, error = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(error):
            code = ingest_main([str(self.root), "--home", str(self.base / "cli-bad")])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output.getvalue())["failed"], 1)

    def test_cli_returns_two_when_the_root_is_missing(self):
        error = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(error):
            code = ingest_main([str(self.base / "nope"), "--home", str(self.base / "cli-none")])
        self.assertEqual(code, 2)
        self.assertIn("does not exist", error.getvalue())

    def test_annotations_resolve_after_the_missing_Any_fix(self):
        # Regression: both functions annotate with ``Any``; without the import
        # this raises NameError when anything introspects the signatures.
        self.assertIn("return", get_type_hints(discover_text_files))
        self.assertIn("return", get_type_hints(ingest_text_file))


if __name__ == "__main__":
    unittest.main()
