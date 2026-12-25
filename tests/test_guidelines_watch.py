# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Tests for the guidelines release watch (EG-DEV-11, .eg.yaml pin per ADR-0003).

Run from the repository root: python3 -m unittest discover -s tests -p 'test_*.py'
"""

import unittest
from unittest import mock

import support  # noqa: F401  # puts .github/workflows/tools on sys.path
import guidelines_watch


class GuidelinesWatchTests(unittest.TestCase):
    """Cover the upstream version comparison and issue flow of the watch."""

    def test_parse_version(self) -> None:
        """Plain versions parse with or without leading v; anything else is rejected."""
        self.assertEqual(guidelines_watch.parse_version("v1.3.0"), (1, 3, 0))
        self.assertEqual(guidelines_watch.parse_version("2.0.0"), (2, 0, 0))
        self.assertIsNone(guidelines_watch.parse_version("v1.3.0-rc1"))
        self.assertIsNone(guidelines_watch.parse_version("main"))

    def test_is_newer(self) -> None:
        """Strictly newer stable versions compare greater, everything else not."""
        self.assertTrue(guidelines_watch.is_newer("v1.3.0", "1.0.0"))
        self.assertTrue(guidelines_watch.is_newer("v2.0.0", "1.9.9"))
        self.assertFalse(guidelines_watch.is_newer("v1.3.0", "1.3.0"))
        self.assertFalse(guidelines_watch.is_newer("v1.0.0", "1.3.0"))
        self.assertFalse(guidelines_watch.is_newer("not-a-version", "1.3.0"))

    def test_read_pin_reads_eg_yaml(self) -> None:
        """The pin comes from guidelines_version in .eg.yaml, normalized without v."""
        with mock.patch.object(
            guidelines_watch.Path,
            "read_text",
            return_value="guidelines_version: 2.0.0\nguidelines_repository: https://example.invalid\n",
        ):
            self.assertEqual(guidelines_watch.read_pin(), "2.0.0")

    def test_read_pin_missing_version_fails(self) -> None:
        """A config without guidelines_version raises a RuntimeError."""
        with mock.patch.object(guidelines_watch.Path, "read_text", return_value="schema_version: 1\n"):
            with self.assertRaises(RuntimeError):
                guidelines_watch.read_pin()

    def test_main_current_pin_needs_no_issue(self) -> None:
        """A current pin produces no issue and exits successfully."""
        with mock.patch.object(guidelines_watch, "read_pin", return_value="2.0.0"), mock.patch.object(
            guidelines_watch, "run_gh", return_value="v2.0.0"
        ) as gh:
            self.assertEqual(guidelines_watch.main(), 0)
            self.assertEqual(gh.call_count, 1)

    def test_main_opens_issue_when_behind(self) -> None:
        """A newer upstream release opens exactly one typed issue."""
        calls = []

        def fake_gh(args: list[str]) -> str:
            calls.append(args)
            if args[0] == "api":
                return "v9.9.9"
            if args[1] == "list":
                return ""
            if args[1] == "create":
                return "https://github.com/johkoenig/nextcloud-webdavbackup/issues/999"
            raise AssertionError(args)

        with mock.patch.object(guidelines_watch, "read_pin", return_value="1.0.0"), mock.patch.object(
            guidelines_watch, "run_gh", side_effect=fake_gh
        ):
            self.assertEqual(guidelines_watch.main(), 0)
        create_calls = [c for c in calls if c[1] == "create"]
        self.assertEqual(len(create_calls), 1)
        self.assertIn("--type", create_calls[0])
        self.assertIn("Task", create_calls[0])
        self.assertIn(".eg.yaml", create_calls[0][create_calls[0].index("--body") + 1])

    def test_main_skips_duplicate_issue(self) -> None:
        """An existing open issue for the version prevents a duplicate."""
        calls = []

        def fake_gh(args: list[str]) -> str:
            calls.append(args)
            if args[0] == "api":
                return "v9.9.9"
            if args[1] == "list":
                return "42"
            raise AssertionError(args)

        with mock.patch.object(guidelines_watch, "read_pin", return_value="1.0.0"), mock.patch.object(
            guidelines_watch, "run_gh", side_effect=fake_gh
        ):
            self.assertEqual(guidelines_watch.main(), 0)
        self.assertFalse(any(c[1] == "create" for c in calls))

    def test_main_reports_api_failure(self) -> None:
        """An upstream API failure exits with the error code 2."""
        with mock.patch.object(guidelines_watch, "read_pin", return_value="1.0.0"), mock.patch.object(
            guidelines_watch, "run_gh", side_effect=RuntimeError("boom")
        ):
            self.assertEqual(guidelines_watch.main(), 2)

    def test_main_reports_unreadable_pin(self) -> None:
        """An unreadable .eg.yaml exits with the error code 2."""
        with mock.patch.object(guidelines_watch, "read_pin", side_effect=RuntimeError("missing")):
            self.assertEqual(guidelines_watch.main(), 2)


if __name__ == "__main__":
    unittest.main()
