# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Tests for .github/workflows/tools/known_unfixed.py (EG-SEC-32 shared state)."""

import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import known_unfixed as ku


def valid_entry_dict(**overrides: Any) -> dict[str, Any]:
    """Build a valid entry dict with optional field overrides.

    Args:
        **overrides (Any): Field values to override.

    Returns:
        dict[str, Any]: A valid known-unfixed entry dictionary.
    """
    entry: dict[str, Any] = {
        "ecosystem": "pip",
        "id": "GHSA-1",
        "package": "example",
        "version": "1.0.0",
        "issue": "#9",
        "reason": "no fix yet",
    }
    entry.update(overrides)
    return entry


class LoadEntriesTests(unittest.TestCase):
    """Schema validation fails closed on every malformation."""

    def write(self, directory: str, content: str) -> Path:
        """Write known-unfixed.json into a temporary directory.

        Args:
            directory (str): Temporary directory path.
            content (str): File content to write.

        Returns:
            Path: The temporary directory path.
        """
        path = Path(directory) / ku.ALLOWLIST_FILE
        path.write_text(content, encoding="utf-8")
        return Path(directory)

    def test_missing_file_yields_empty(self) -> None:
        with TemporaryDirectory() as directory:
            self.assertEqual([], ku.load_entries(Path(directory)))

    def test_empty_entries_yields_empty(self) -> None:
        with TemporaryDirectory() as directory:
            root = self.write(directory, '{"entries": []}')
            self.assertEqual([], ku.load_entries(root))

    def test_valid_entry_loaded(self) -> None:
        with TemporaryDirectory() as directory:
            root = self.write(directory, json.dumps({"entries": [valid_entry_dict()]}))
            entries = ku.load_entries(root)
            self.assertEqual(1, len(entries))
            self.assertEqual("pip", entries[0].ecosystem)
            self.assertEqual("GHSA-1", entries[0].id)
            self.assertEqual("#9", entries[0].issue)

    def test_invalid_json_fails(self) -> None:
        with TemporaryDirectory() as directory:
            root = self.write(directory, "not json")
            with self.assertRaises(ValueError):
                ku.load_entries(root)

    def test_non_object_fails(self) -> None:
        with TemporaryDirectory() as directory:
            root = self.write(directory, '["array"]')
            with self.assertRaises(ValueError):
                ku.load_entries(root)

    def test_missing_entries_list_fails(self) -> None:
        with TemporaryDirectory() as directory:
            root = self.write(directory, '{"no_entries": true}')
            with self.assertRaises(ValueError):
                ku.load_entries(root)

    def test_non_dict_entry_fails(self) -> None:
        """Regression: non-dict entries were silently discarded."""
        with TemporaryDirectory() as directory:
            root = self.write(directory, '{"entries": ["not-an-object"]}')
            with self.assertRaises(ValueError):
                ku.load_entries(root)

    def test_missing_required_field_fails(self) -> None:
        for field in ku.REQUIRED_FIELDS:
            with self.subTest(field=field):
                with TemporaryDirectory() as directory:
                    entry = valid_entry_dict()
                    del entry[field]
                    root = self.write(directory, json.dumps({"entries": [entry]}))
                    with self.assertRaises(ValueError):
                        ku.load_entries(root)

    def test_empty_required_field_fails(self) -> None:
        with TemporaryDirectory() as directory:
            root = self.write(directory, json.dumps({"entries": [valid_entry_dict(reason="  ")]}))
            with self.assertRaises(ValueError):
                ku.load_entries(root)

    def test_invalid_ecosystem_fails(self) -> None:
        with TemporaryDirectory() as directory:
            root = self.write(directory, json.dumps({"entries": [valid_entry_dict(ecosystem="npm")]}))
            with self.assertRaises(ValueError):
                ku.load_entries(root)

    def test_invalid_issue_reference_fails(self) -> None:
        with TemporaryDirectory() as directory:
            root = self.write(directory, json.dumps({"entries": [valid_entry_dict(issue="not-an-issue")]}))
            with self.assertRaises(ValueError):
                ku.load_entries(root)

    def test_issue_url_reference_accepted(self) -> None:
        with TemporaryDirectory() as directory:
            entry = valid_entry_dict(issue="https://github.com/owner/repo/issues/42")
            root = self.write(directory, json.dumps({"entries": [entry]}))
            entries = ku.load_entries(root)
            self.assertEqual(1, len(entries))


class FindMatchTests(unittest.TestCase):
    """Matching requires ecosystem + id + package + version."""

    def entry(self, **overrides: Any) -> ku.KnownUnfixedEntry:
        """Build an entry with overrides.

        Args:
            **overrides (Any): Field overrides.

        Returns:
            ku.KnownUnfixedEntry: The constructed entry.
        """
        data = valid_entry_dict(**overrides)
        return ku.KnownUnfixedEntry(
            ecosystem=data["ecosystem"],
            id=data["id"],
            package=data["package"],
            version=data["version"],
            issue=data["issue"],
            reason=data["reason"],
        )

    def test_exact_match(self) -> None:
        entries = [self.entry()]
        result = ku.find_match(entries, "pip", "GHSA-1", "example", "1.0.0")
        self.assertIsNotNone(result)

    def test_ecosystem_mismatch(self) -> None:
        entries = [self.entry(ecosystem="composer")]
        self.assertIsNone(ku.find_match(entries, "pip", "GHSA-1", "example", "1.0.0"))

    def test_id_mismatch(self) -> None:
        entries = [self.entry(id="GHSA-2")]
        self.assertIsNone(ku.find_match(entries, "pip", "GHSA-1", "example", "1.0.0"))

    def test_package_mismatch(self) -> None:
        entries = [self.entry(package="other")]
        self.assertIsNone(ku.find_match(entries, "pip", "GHSA-1", "example", "1.0.0"))

    def test_version_mismatch(self) -> None:
        entries = [self.entry(version="2.0.0")]
        self.assertIsNone(ku.find_match(entries, "pip", "GHSA-1", "example", "1.0.0"))


class FindStaleTests(unittest.TestCase):
    """Stale detection is filtered by ecosystem."""

    def entry(self, **overrides: Any) -> ku.KnownUnfixedEntry:
        """Build an entry with overrides.

        Args:
            **overrides (Any): Field overrides.

        Returns:
            ku.KnownUnfixedEntry: The constructed entry.
        """
        data = valid_entry_dict(**overrides)
        return ku.KnownUnfixedEntry(
            ecosystem=data["ecosystem"],
            id=data["id"],
            package=data["package"],
            version=data["version"],
            issue=data["issue"],
            reason=data["reason"],
        )

    def test_matching_entry_not_stale(self) -> None:
        entries = [self.entry()]
        keys = {("GHSA-1", "example", "1.0.0")}
        self.assertEqual([], ku.find_stale(entries, "pip", keys))

    def test_non_matching_entry_is_stale(self) -> None:
        entries = [self.entry()]
        self.assertEqual(1, len(ku.find_stale(entries, "pip", set())))

    def test_other_ecosystem_ignored(self) -> None:
        entries = [self.entry(ecosystem="composer")]
        self.assertEqual([], ku.find_stale(entries, "pip", set()))

    def test_stale_errors_include_removal_instructions(self) -> None:
        entries = [self.entry()]
        stale = ku.find_stale(entries, "pip", set())
        errors = ku.stale_errors(stale, "pip")
        self.assertEqual(1, len(errors))
        self.assertIn("remove the entry", errors[0])
        self.assertIn("#9", errors[0])


class VerifyIssuesTests(unittest.TestCase):
    """GitHub issue verification fails closed and protects identities."""

    def entry(self, issue: str = "#9") -> ku.KnownUnfixedEntry:
        """Build an entry with the given issue reference.

        Args:
            issue (str): Issue reference.

        Returns:
            ku.KnownUnfixedEntry: The constructed entry.
        """
        return ku.KnownUnfixedEntry(
            ecosystem="pip",
            id="GHSA-1",
            package="example",
            version="1.0.0",
            issue=issue,
            reason="no fix yet",
        )

    def fake_urlopen(self, response: dict[str, Any]) -> Any:
        """Build a fake urlopen returning the given JSON response.

        Args:
            response (dict[str, Any]): Mocked API response body.

        Returns:
            Any: A callable suitable for patching urllib.request.urlopen.
        """
        import email.message
        import urllib.response

        def call(request: object, **kwargs: object) -> Any:
            body = json.dumps(response).encode()
            result = urllib.response.addinfourl(io.BytesIO(body), email.message.Message(), "https://api.github.com")
            result.code = 200
            return result

        return call

    def test_empty_entries_no_network(self) -> None:
        def fail(request: object, **kwargs: object) -> Any:
            raise AssertionError("network not expected")

        with patch("urllib.request.urlopen", side_effect=fail):
            self.assertEqual([], ku.verify_issues([]))

    def test_missing_token_fails_closed(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            errors = ku.verify_issues([self.entry()])
            self.assertEqual(1, len(errors))
            self.assertIn("GITHUB_TOKEN", errors[0])

    def test_open_security_labeled_issue_passes(self) -> None:
        response = {"state": "open", "labels": [{"name": "security"}]}
        with (
            patch("urllib.request.urlopen", side_effect=self.fake_urlopen(response)),
            patch.dict("os.environ", {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r"}),
        ):
            self.assertEqual([], ku.verify_issues([self.entry()]))

    def test_closed_issue_fails(self) -> None:
        response = {"state": "closed", "labels": [{"name": "security"}]}
        with (
            patch("urllib.request.urlopen", side_effect=self.fake_urlopen(response)),
            patch.dict("os.environ", {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r"}),
        ):
            errors = ku.verify_issues([self.entry()])
            self.assertEqual(1, len(errors))
            self.assertIn("not open", errors[0])

    def test_missing_security_label_fails(self) -> None:
        response = {"state": "open", "labels": [{"name": "bug"}]}
        with (
            patch("urllib.request.urlopen", side_effect=self.fake_urlopen(response)),
            patch.dict("os.environ", {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r"}),
        ):
            errors = ku.verify_issues([self.entry()])
            self.assertEqual(1, len(errors))
            self.assertIn("security", errors[0])

    def test_string_labels_accepted(self) -> None:
        response = {"state": "open", "labels": ["security"]}
        with (
            patch("urllib.request.urlopen", side_effect=self.fake_urlopen(response)),
            patch.dict("os.environ", {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r"}),
        ):
            self.assertEqual([], ku.verify_issues([self.entry()]))

    def test_api_error_fails_closed(self) -> None:
        def fail(request: object, **kwargs: object) -> Any:
            raise OSError("network down")

        with (
            patch("urllib.request.urlopen", side_effect=fail),
            patch.dict("os.environ", {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r"}),
        ):
            errors = ku.verify_issues([self.entry()])
            self.assertEqual(1, len(errors))
            self.assertIn("cannot verify", errors[0])

    def test_no_identity_leak_in_errors(self) -> None:
        """Issue titles, bodies, and contributor names never appear in errors."""
        response = {
            "state": "closed",
            "labels": [],
            "title": "Secret vulnerability details",
            "body": "Sensitive body text",
            "user": {"login": "contributor-name"},
        }
        with (
            patch("urllib.request.urlopen", side_effect=self.fake_urlopen(response)),
            patch.dict("os.environ", {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r"}),
        ):
            errors = ku.verify_issues([self.entry()])
            combined = " ".join(errors)
            self.assertNotIn("Secret vulnerability details", combined)
            self.assertNotIn("Sensitive body text", combined)
            self.assertNotIn("contributor-name", combined)


class FixAvailabilityFromPipTests(unittest.TestCase):
    """pip fix_versions tri-state evaluation."""

    def test_nonempty_list_is_available(self) -> None:
        result = ku.fix_availability_from_pip(["1.0.1"])
        self.assertEqual(ku.FIX_AVAILABLE, result.status)
        self.assertEqual(["1.0.1"], result.fix_versions)

    def test_empty_list_is_none(self) -> None:
        result = ku.fix_availability_from_pip([])
        self.assertEqual(ku.FIX_NONE, result.status)

    def test_missing_is_unknown(self) -> None:
        result = ku.fix_availability_from_pip(None)
        self.assertEqual(ku.FIX_UNKNOWN, result.status)

    def test_non_list_is_unknown(self) -> None:
        result = ku.fix_availability_from_pip("1.0.1")
        self.assertEqual(ku.FIX_UNKNOWN, result.status)

    def test_non_string_item_is_unknown(self) -> None:
        result = ku.fix_availability_from_pip([123])
        self.assertEqual(ku.FIX_UNKNOWN, result.status)


if __name__ == "__main__":
    unittest.main()
