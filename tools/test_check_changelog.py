# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Tests for the changelog structure check (EG-DOC-08)."""

import unittest

import check_changelog

VALID = """# Changelog

## [Unreleased]

### Added

### Changed

### Deprecated

### Removed

### Fixed

### Security

## [1.1.0] - 2026-12-21

### Added

- Something ([#1](https://example.com/issues/1))

## [1.0.0] - 2026-12-19

### Added

- Initial release

[1.1.0]: https://example.com/releases/tag/v1.1.0
[1.0.0]: https://example.com/releases/tag/v1.0.0
"""


class ChangelogTests(unittest.TestCase):
    """Exercise the Keep-a-Changelog structure checks."""

    def test_valid_changelog_passes(self) -> None:
        """A well-formed changelog is accepted."""
        self.assertEqual([], check_changelog.changelog_errors(VALID))

    def test_prerelease_heading_passes(self) -> None:
        """A SemVer pre-release heading such as 0.1.0-alpha.1 is accepted."""
        content = VALID.replace("## [1.1.0] - 2026-12-21", "## [1.1.0-alpha.1] - 2026-12-21", 1)
        self.assertEqual([], check_changelog.changelog_errors(content))

    def test_missing_unreleased_fails(self) -> None:
        """A changelog without an Unreleased heading is reported."""
        content = VALID.replace("## [Unreleased]", "## [1.2.0] - 2026-12-22", 1)
        errors = check_changelog.changelog_errors(content)
        self.assertTrue(any("Unreleased" in error for error in errors))

    def test_missing_category_fails(self) -> None:
        """An Unreleased section without all six categories is reported."""
        content = VALID.replace("### Security\n", "", 1)
        errors = check_changelog.changelog_errors(content)
        self.assertTrue(any("Security" in error for error in errors))

    def test_versions_not_newest_first_fails(self) -> None:
        """Release sections out of order are reported."""
        content = VALID.replace("## [1.1.0] - 2026-12-21", "## [0.9.0] - 2026-12-21", 1)
        errors = check_changelog.changelog_errors(content)
        self.assertTrue(any("newest first" in error for error in errors))

    def test_repository_changelog_passes(self) -> None:
        """The repository's own changelog satisfies the structure."""
        with open(check_changelog.CHANGELOG, encoding="utf-8") as changelog_file:
            self.assertEqual([], check_changelog.changelog_errors(changelog_file.read()))


if __name__ == "__main__":
    unittest.main()
