"""A version declared in three places will disagree; this is the check that says so."""
from __future__ import annotations

import pathlib
import re
import unittest

import vera_bishop

PACKAGE = pathlib.Path(vera_bishop.__file__).parent


def _file_version() -> str:
    return (PACKAGE / "VERSION").read_text(encoding="utf-8").strip()


class TestVersionAgreement(unittest.TestCase):
    def test_the_package_attribute_is_the_version_file(self):
        """`__init__` reads VERSION; it must not be able to drift from it."""
        self.assertEqual(vera_bishop.__version__, _file_version())

    def test_the_version_file_is_the_newest_changelog_entry(self):
        """A release note nobody bumped for is a release note nobody can trust."""
        changelog = (PACKAGE / "CHANGELOG.md").read_text(encoding="utf-8")
        headings = re.findall(r"^## (\d+\.\d+\.\d+) ", changelog, re.MULTILINE)
        self.assertTrue(headings, "no dated changelog entry found")
        self.assertEqual(
            headings[0],
            _file_version(),
            "VERSION and the newest changelog entry disagree — bump both",
        )

    def test_the_version_looks_like_a_release(self):
        self.assertRegex(_file_version(), r"^\d+\.\d+\.\d+$")

    def test_a_copy_without_the_file_still_imports(self):
        """The fallback is the only reason a bare install can start."""
        self.assertTrue(vera_bishop._read_version("9.9.9"))
        self.assertEqual(vera_bishop._read_version.__defaults__, ("0.0.0",))


if __name__ == "__main__":
    unittest.main()
