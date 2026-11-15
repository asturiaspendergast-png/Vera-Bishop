"""Tests — the split repository's copy of this package.

``split_repos/vera-bishop`` is a plain mirror, so "the two are identical" is a
claim until something checks it. ``vera_bishop/tools/mirror_check.py`` is that
check, and this module runs it in the normal suite: drift fails a test.

A standalone checkout of the package has no ``split_repos/`` beside it, so the
two mirror tests skip there and say why. They do not pass silently, and the
comparison logic is still exercised by the temporary-tree tests below.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from vera_bishop.tools import mirror_check


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _git_init(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)


def _stage(repository: Path, relative: str) -> None:
    subprocess.run(
        ["git", "-C", str(repository), "add", "--", relative],
        check=True,
        capture_output=True,
    )


class SplitMirrorTest(unittest.TestCase):
    def test_the_mirror_matches_this_package(self):
        report = mirror_check.check()
        if not report.available:
            self.skipTest(report.reason)
        self.assertTrue(
            report.clean,
            "the split repository copy has drifted:\n"
            + "\n".join(report.rows())
            + "\nreview the source differences and sync them deliberately; "
            "do not use --apply blindly",
        )

    def test_the_check_compares_the_whole_package_not_a_sample(self):
        report = mirror_check.check()
        if not report.available:
            self.skipTest(report.reason)
        # A check that compares nothing reports clean for the wrong reason.
        tracked = mirror_check.tracked_files_under(mirror_check.PACKAGE_ROOT)
        if tracked is None:
            self.skipTest("the source package is not a Git checkout")
        self.assertGreater(report.compared, 100)
        self.assertEqual(report.compared, len(tracked))


@unittest.skipUnless(shutil.which("git"), "git is required to build the temporary repository")
class GitTrackedSourceTest(unittest.TestCase):
    """``--apply`` mirrors the Git index, never local work-in-progress."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.source_repo = base / "source"
        self.mirror_repo = base / "mirror"
        self.source = self.source_repo / "vera_bishop"
        self.mirror = self.mirror_repo / "vera_bishop"
        _git_init(self.source_repo)
        _git_init(self.mirror_repo)

        _write(self.source, "tracked.py", "tracked source\n")
        _stage(self.source_repo, "vera_bishop/tracked.py")
        _write(self.source, "untracked.py", "local work in progress\n")

        _write(self.mirror, "tracked.py", "tracked source\n")
        _write(self.mirror, "mirror_only.py", "not in the source index\n")

    def test_apply_mirrors_only_tracked_source_and_removes_mirror_extras(self):
        before, after = mirror_check.apply(mirror=self.mirror, source=self.source)

        self.assertTrue(before.available)
        self.assertEqual(before.compared, 1, "the untracked source file is not compared")
        self.assertEqual(before.differing, ())
        self.assertEqual(before.missing, ())
        self.assertEqual(before.extra, ("mirror_only.py",))
        self.assertIn("mirror_only.py", "\n".join(before.rows()))

        self.assertTrue((self.source / "untracked.py").is_file())
        self.assertFalse(
            (self.mirror / "untracked.py").exists(),
            "an untracked source file must not be copied",
        )
        self.assertFalse(
            (self.mirror / "mirror_only.py").exists(),
            "a mirror-only file must be removed by --apply",
        )
        self.assertTrue((self.mirror / "tracked.py").is_file())
        self.assertTrue(after.clean, after.rows())
        self.assertEqual(after.compared, 1)


class MirrorComparisonTest(unittest.TestCase):
    """The detection logic, on trees small enough to state exactly."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = Path(self.tmp.name) / "source"
        self.mirror = Path(self.tmp.name) / "mirror"
        _write(self.source, "package/keep.py", "same\n")
        _write(self.source, "package/edit.py", "new\n")
        _write(self.source, "package/new.py", "added\n")
        _write(self.mirror, "package/keep.py", "same\n")
        _write(self.mirror, "package/edit.py", "old\n")
        _write(self.mirror, "package/stale.py", "removed upstream\n")

    def _compare(self):
        return mirror_check.compare(self.source / "package", self.mirror / "package")

    def test_it_names_every_differing_missing_and_extra_path(self):
        report = self._compare()
        self.assertTrue(report.available)
        self.assertFalse(report.clean)
        self.assertEqual(report.differing, ("edit.py",))
        self.assertEqual(report.missing, ("new.py",))
        self.assertEqual(report.extra, ("stale.py",))
        self.assertIn("  differs   edit.py", report.rows())
        self.assertEqual(report.compared, 3)

    def test_ignored_artefacts_do_not_count_as_drift(self):
        _write(self.mirror, "package/__pycache__/keep.cpython-312.pyc", "binary-ish\n")
        _write(self.mirror, "package/stale.pyc", "binary-ish\n")
        report = self._compare()
        self.assertEqual(report.extra, ("stale.py",),
                         "compiled artefacts are ignored without hiding source")

    def test_generated_godot_state_does_not_hide_real_source_drift(self):
        _write(
            self.source,
            "package/limbs/godot_project/main.gd",
            "new body\n",
        )
        _write(
            self.mirror,
            "package/limbs/godot_project/main.gd",
            "old body\n",
        )
        _write(
            self.mirror,
            "package/limbs/godot_project/.godot/uid_cache.bin",
            "generated uid cache\n",
        )
        report = self._compare()
        self.assertEqual(
            report.differing,
            ("edit.py", "limbs/godot_project/main.gd"),
        )
        self.assertEqual(report.extra, ("stale.py",))

    def test_generated_godot_state_does_not_count_as_drift(self):
        _write(
            self.mirror,
            "package/limbs/godot_project/.godot/editor/filesystem_cache8",
            "generated editor cache\n",
        )
        _write(
            self.mirror,
            "package/limbs/godot_project/.godot/uid_cache.bin",
            "generated uid cache\n",
        )
        report = self._compare()
        self.assertEqual(report.extra, ("stale.py",),
                         "the generated .godot tree must not count as source drift")

    def test_a_dot_godot_directory_outside_the_godot_project_is_source(self):
        _write(self.mirror, "package/other/.godot/notes.txt", "not generated here\n")
        report = self._compare()
        self.assertIn("other/.godot/notes.txt", report.extra)

    def test_a_missing_mirror_is_unavailable_not_clean(self):
        report = mirror_check.compare(self.source / "package", Path(self.tmp.name) / "absent")
        self.assertFalse(report.available)
        self.assertFalse(report.clean)
        self.assertIn("no mirror checkout", report.reason)

    def test_identical_trees_are_clean(self):
        report = mirror_check.compare(self.source / "package", self.source / "package")
        self.assertTrue(report.clean)
        self.assertEqual(report.rows(), [])


if __name__ == "__main__":
    unittest.main()
