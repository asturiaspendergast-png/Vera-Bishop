"""The intake import must write intake, record what it did, and repeat safely."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "intake_import.py"


def load():
    spec = importlib.util.spec_from_file_location("intake_import", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ImportArchiveTest(unittest.TestCase):
    def setUp(self):
        self.module = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.here = Path(self.tmp.name)
        # Keep the audit record out of the repository's own intake/.
        self.module.INTAKE = self.here / "intake"
        self.zip = self.here / "pull.zip"
        with zipfile.ZipFile(self.zip, "w") as archive:
            archive.writestr("Pack/inner/README.md", "# readme\n")
            archive.writestr("Pack/inner/core/brain.py", "print('x')\n")
            archive.writestr("Pack/__MACOSX/._README.md", "junk")
            archive.writestr("Pack/__pycache__/brain.cpython-311.pyc", "junk")
            archive.writestr("Pack/.DS_Store", "junk")

    def test_paths_survive_and_junk_is_skipped(self):
        record = self.module.import_archive(self.zip, self.here / "target")
        self.assertEqual(record["extracted"], 2)
        self.assertEqual(record["skipped"], 3)
        target = self.here / "target"
        self.assertTrue((target / "Pack/inner/README.md").is_file())
        self.assertEqual((target / "Pack/inner/core/brain.py").read_text(), "print('x')\n")
        self.assertFalse((target / "Pack/__MACOSX").exists())

    def test_reimport_is_a_no_op(self):
        first = self.module.import_archive(self.zip, self.here / "target")
        second = self.module.import_archive(self.zip, self.here / "target")
        self.assertEqual(first["extracted"], 2)
        self.assertEqual(second["extracted"], 0)
        self.assertEqual(second["same"], 2)

    def test_a_changed_file_is_replaced(self):
        target = self.here / "target"
        self.module.import_archive(self.zip, target)
        (target / "Pack/inner/README.md").write_text("stale\n")
        record = self.module.import_archive(self.zip, target)
        self.assertEqual(record["overwritten"], 1)
        self.assertEqual((target / "Pack/inner/README.md").read_text(), "# readme\n")

    def test_traversal_is_refused(self):
        with self.assertRaises(SystemExit):
            self.module.safe("../escape.txt")

    def test_record_names_every_archive(self):
        record = self.module.import_archive(self.zip, self.here / "target")
        path = self.module.write_record("lab", [record])
        payload = json.loads(path.read_text())
        self.assertEqual(payload["label"], "lab")
        self.assertEqual(payload["totals"]["extracted"], 2)
        self.assertEqual(payload["archives"][0]["archive"], "pull.zip")


if __name__ == "__main__":
    unittest.main()
