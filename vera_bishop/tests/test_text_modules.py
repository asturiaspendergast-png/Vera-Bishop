"""Recovering the numbered modules: choose on evidence, admit what is truncated.

The archive holds ten copies of each module, some cut off mid-file. A recovery
tool that silently picks the first copy is worse than no tool, because the
truncation then looks like the original. These tests pin the selection rule:
prefer a copy that parses, then the longest, then archive order.
"""
from __future__ import annotations

import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from vera_bishop.tools import text_modules


def module_text(number: int, path: str, *, lines: int = 50) -> str:
    head = (
        '"""\n'
        f"Vera Bishop — {path}\n"
        + "=" * 40 + "\n\n"
        f"Module: {number:03d}\n"
        "Version: 0.1.0\n"
        '"""\n'
        "from dataclasses import dataclass\n"
    )
    body = "".join(f"CONST_{i} = {i}\n" for i in range(lines))
    return head + body


class ExtractionCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="vera-extract-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def archive(self, name: str, files: dict[str, str]) -> Path:
        path = self.tmp / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w") as archive:
            for entry, text in files.items():
                archive.writestr(entry, text)
        return path

    def fenced(self, body: str) -> str:
        return "```python\r\n" + body.replace("\n", "\r\n") + "```\r\n"

    def build(self) -> tuple[dict[str, str], dict]:
        return text_modules.build(self.tmp)


class TestSelection(ExtractionCase):
    def test_prefers_a_copy_that_parses_over_a_longer_broken_one(self):
        good = module_text(901, "core/learning/alpha.py")
        # Genuinely cut off inside a docstring: no trailing quote to strip.
        broken = module_text(901, "core/learning/alpha.py", lines=80) + '"""never closed\n'
        self.archive("a.zip", {"x.txt": self.fenced(good)})
        self.archive("b.zip", {"y.txt": self.fenced(broken)})

        files, doc = self.build()
        self.assertEqual(files["core/learning/alpha.py"], good)
        record = doc["modules"][0]
        self.assertTrue(record["parses"])
        self.assertEqual(record["copies_found"], 2)
        self.assertFalse(record["truncated"])

    def test_a_module_with_no_parsing_copy_is_reported_truncated(self):
        broken = module_text(902, "core/learning/beta.py") + '"""never closed\n'
        self.archive("a.zip", {"x.txt": self.fenced(broken)})

        files, doc = self.build()
        self.assertIn("core/learning/beta.py", files)
        record = doc["modules"][0]
        self.assertFalse(record["parses"])
        self.assertTrue(record["truncated"])
        self.assertEqual(doc["truncated"], [902])
        self.assertNotIn("repaired", record)

    def test_a_trailing_fence_quote_is_repaired_and_recorded(self):
        """Module 102's defect: complete code plus one appended quote."""
        body = module_text(907, "core/learning/eta.py", lines=60)
        self.archive("a.zip", {"x.txt": self.fenced(body + '"""\n')})

        files, doc = self.build()
        record = doc["modules"][0]
        self.assertEqual(files["core/learning/eta.py"], body)
        self.assertTrue(record["parses"])
        self.assertFalse(record["truncated"])
        self.assertIn("fence artifact", record["repaired"])
        # Both digests are kept: what was written, and what was pasted.
        self.assertEqual(len(record["sha256"]), 64)
        self.assertNotEqual(record["sha256"], record["sha256_recovered"])

    def test_an_unfenced_paste_is_still_recovered(self):
        """Modules 107-109 were saved as raw text, with no fence at all."""
        raw = module_text(903, "core/memory/gamma.py")
        self.archive("a.zip", {"plain.txt": raw.replace("\n", "\r\n")})

        files, _ = self.build()
        self.assertIn("core/memory/gamma.py", files)

    def test_provenance_names_the_archive_and_the_entry(self):
        self.archive("a.zip", {"nested/x.txt": self.fenced(module_text(904, "core/learning/delta.py"))})
        _, doc = self.build()
        record = doc["modules"][0]
        self.assertEqual(record["source_zip"], "a.zip")
        self.assertTrue(record["source_entry"].endswith("x.txt"))
        self.assertEqual(len(record["sha256"]), 64)


class TestDeterminism(ExtractionCase):
    def test_building_twice_produces_the_same_tree_and_manifest(self):
        self.archive("a.zip", {"x.txt": self.fenced(module_text(905, "core/learning/epsilon.py"))})
        self.archive("b.zip", {"y.txt": self.fenced(module_text(906, "core/learning/zeta.py"))})

        first_files, first_doc = self.build()
        second_files, second_doc = self.build()
        self.assertEqual(first_files, second_files)
        self.assertEqual(text_modules.render_doc(first_doc), text_modules.render_doc(second_doc))

    def test_check_mode_agrees_with_a_fresh_write(self):
        self.archive("a.zip", {"x.txt": self.fenced(module_text(907, "core/learning/eta.py"))})
        out = self.tmp / "out"
        self.assertEqual(text_modules.main(["--root", str(self.tmp), "--out", str(out)]), 0)
        self.assertEqual(text_modules.main(["--root", str(self.tmp), "--out", str(out), "--check"]), 0)

        (out / "core/learning/eta.py").write_text("tampered\n", encoding="utf-8")
        self.assertEqual(text_modules.main(["--root", str(self.tmp), "--out", str(out), "--check"]), 1)


if __name__ == "__main__":
    unittest.main()
