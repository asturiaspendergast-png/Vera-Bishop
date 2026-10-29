"""One write policy, and the proof that extracting it did not move a byte.

The six stores used to carry their own copy of `save`. These tests pin the
format itself, not just the round trip: a round trip passes even if the indent
changed, and the format is what other tools read.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from vera_bishop.bark.persistence import read_json, write_json
from vera_bishop.branches.cognition.association import AssociationMemory
from vera_bishop.branches.cognition.contradiction import ContradictionLog


class FormatTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory(prefix="vera-persistence-")
        self.root = Path(self.directory.name)

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_the_format_is_pinned_byte_for_byte(self) -> None:
        target = self.root / "store.json"
        write_json({"b": 2, "a": "é"}, target)
        self.assertEqual(target.read_text(encoding="utf-8"), '{\n "a": "é",\n "b": 2\n}')

    def test_parent_directories_are_created_and_no_temporary_survives(self) -> None:
        target = self.root / "deep" / "nested" / "store.json"
        write_json({"a": 1}, target)
        self.assertTrue(target.is_file())
        self.assertEqual(list(target.parent.glob("*.tmp")), [])

    def test_serialising_failure_leaves_the_previous_file_intact(self) -> None:
        target = self.root / "store.json"
        write_json({"a": 1}, target)
        before = target.read_text(encoding="utf-8")
        with self.assertRaises(TypeError):
            write_json({"a": object()}, target)
        self.assertEqual(target.read_text(encoding="utf-8"), before)
        self.assertEqual(list(self.root.glob("*.tmp")), [])

    def test_read_returns_what_write_wrote(self) -> None:
        target = self.root / "store.json"
        payload = {"z": [1, 2], "a": {"nested": True}}
        write_json(payload, target)
        self.assertEqual(read_json(target), payload)

    def test_malformed_json_raises_rather_than_repairing(self) -> None:
        target = self.root / "store.json"
        target.write_text("{not json", encoding="utf-8")
        with self.assertRaises(json.JSONDecodeError):
            read_json(target)


class StoreRoundTripTests(unittest.TestCase):
    """Two of the six real stores, saved and reopened through the shared path."""

    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory(prefix="vera-store-")
        self.root = Path(self.directory.name)

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_association_survives_save_and_open(self) -> None:
        store = AssociationMemory(path=self.root / "association.json")
        store.save()
        reopened = AssociationMemory.open(self.root)
        self.assertEqual(reopened.to_dict(), store.to_dict())

    def test_contradiction_log_survives_save_and_open(self) -> None:
        log = ContradictionLog(path=self.root / "contradiction.json")
        log.save()
        reopened = ContradictionLog.open_log(self.root)
        self.assertEqual(reopened.to_dict(), log.to_dict())

    def test_saving_to_an_explicit_path_overrides_the_home(self) -> None:
        store = AssociationMemory(path=self.root / "typed.json")
        elsewhere = self.root / "explicit.json"
        self.assertEqual(store.save(elsewhere), elsewhere)
        self.assertTrue(elsewhere.is_file())

    def test_a_store_with_no_path_saves_nothing(self) -> None:
        self.assertIsNone(AssociationMemory().save())


if __name__ == "__main__":
    unittest.main()
