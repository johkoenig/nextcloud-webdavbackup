# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Tests for fail-closed, explicitly approved, exact-commit release finalization."""

import base64
import io
import itertools
import json
import os
import re
import subprocess
import sys
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import cast
from unittest.mock import patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import release_tag

COMMIT = "1" * 40
PREVIOUS_COMMIT = "3" * 40
OTHER_COMMIT = "2" * 40
ANNOTATED_TAG_SHA = "a" * 40
COMMIT_256 = "1" * 64
PREVIOUS_COMMIT_256 = "3" * 64
OTHER_COMMIT_256 = "2" * 64
ANNOTATED_TAG_SHA_256 = "a" * 64
TAG = "v1.2.3"
DETACHED_TAG = "untagged-8ca8586ebb1d5ad62998"
REPOSITORY = "example/project"
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
NOTES = "### Security\n\n- Automate release finalization.\n"


def content_response(content: str) -> dict[str, str]:
    """Build a synthetic GitHub contents API response with wrapped base64.

    Args:
        content (str): UTF-8 file content to encode.

    Returns:
        dict[str, str]: Contents API response with base64 encoding and wrapped content.
    """
    encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
    wrapped = "\n".join(
        encoded[index : index + 60] for index in range(0, len(encoded), 60)
    )
    return {"encoding": "base64", "content": wrapped}


def make_changelog(version: str = "1.2.3", notes: str = NOTES) -> str:
    """Build a changelog with authoritative notes and following sections.

    Args:
        version (str): SemVer version used in the release heading and link definition.
        notes (str): Release notes placed under the version heading.

    Returns:
        str: Changelog text with the version section followed by older sections.
    """
    return (
        "# Changelog\n\n## [Unreleased]\n\n"
        f"## [{version}] - 2026-12-21\n\n{notes}\n"
        "## [1.2.2] - 2026-12-01\n\n### Changed\n\n- Earlier entry.\n\n"
        f"[{version}]: https://example.invalid/releases/{version}\n"
    )


def make_release(
    target: str = COMMIT,
    draft: bool = True,
    body: str = NOTES,
    tag: str = TAG,
    prerelease: bool = False,
    name: str | None = None,
) -> dict[str, object]:
    """Build a synthetic GitHub release with authoritative default state.

    Args:
        target (str): Commit SHA recorded as the release target.
        draft (bool): Draft state of the release.
        body (str): Release notes body.
        tag (str): Tag name attached to the release.
        prerelease (bool): Prerelease flag of the release.
        name (str | None): Release name; the tag is used when omitted.

    Returns:
        dict[str, object]: Synthetic release response dictionary.
    """
    return {
        "id": 7,
        "tag_name": tag,
        "target_commitish": target,
        "name": name if name is not None else tag,
        "body": body,
        "draft": draft,
        "prerelease": prerelease,
    }


def api_result(
    status: int, body: str = "{}", returncode: int = 0
) -> subprocess.CompletedProcess[str]:
    """Build a synthetic gh api result without real headers or credentials.

    Args:
        status (int): HTTP status code announced in the fake status line.
        body (str): Response body placed after the fake headers.
        returncode (int): Exit code of the fake gh process.

    Returns:
        subprocess.CompletedProcess[str]: Synthetic completed process with captured output.
    """
    return subprocess.CompletedProcess(
        args=["gh"],
        returncode=returncode,
        stdout=f"HTTP/2 {status}\r\ncontent-type: application/json\r\n\r\n{body}",
        stderr="synthetic diagnostic",
    )


def check_run_response(
    status: str = "completed",
    conclusion: str | None = "success",
    name: str = release_tag.EG_CHECK_NAME,
) -> dict[str, object]:
    """Build a synthetic exact-head check-run response.

    Args:
        status (str): Check-run status value.
        conclusion (str | None): Check-run conclusion value.
        name (str): Check-run name matched against the required check.

    Returns:
        dict[str, object]: Check-runs API response carrying a single run.
    """
    run = {"id": 9, "name": name, "status": status, "conclusion": conclusion}
    return {"total_count": 1, "check_runs": [run]}


class FakeGitHub:
    """Route release API calls to synthetic in-memory repository state."""

    def __init__(
        self,
        tag_commit: str | None,
        release: object,
        current_tag: str = TAG,
        previous_tag: str = "v1.2.2",
        tag_type: str = "commit",
        other_tags: list[str] | None = None,
    ) -> None:
        """Initialize the fake with synthetic repository state.

        Args:
            tag_commit (str | None): Commit the current tag resolves to, or None when the tag is missing.
            release (object): Initial release state, or None when no release exists.
            current_tag (str): Tag name treated as the requested release tag.
            previous_tag (str): Version recorded at the previous main commit.
            tag_type (str): Git object type of the current tag, 'commit' or 'tag'.
            other_tags (list[str] | None): Additional tag names listed by the tags endpoint.
        """
        self.tag_commit = tag_commit
        self.release = release
        self.current_tag = current_tag
        self.previous_tag = previous_tag
        self.tag_type = tag_type
        self.other_tags = other_tags or ["v1.2.2", "not-semver"]
        self.changelog = make_changelog(current_tag[1:])
        self.commit_sha = COMMIT
        self.fail_publish = False
        self.corrupt_final = False
        self.corrupt_draft_tag = False
        self.corrupt_publish_tag = False
        self.calls: list[tuple[str, str, dict[str, str] | None]] = []

    @property
    def writes(self) -> list[tuple[str, str, dict[str, str] | None]]:
        """Return all attempted write calls for negative-control assertions.

        Returns:
            list[tuple[str, str, dict[str, str] | None]]: Recorded (method, endpoint, fields) write calls.
        """
        return [
            call for call in self.calls if call[0] in {"POST", "PATCH", "PUT", "DELETE"}
        ]

    @property
    def release_state(self) -> dict[str, object]:
        """Return the synthetic release state as a dictionary for assertions.

        Returns:
            dict[str, object]: The current release state dictionary.

        Raises:
            AssertionError: When the synthetic state holds no release dictionary.
        """
        release = self.release
        if not isinstance(release, dict):
            raise AssertionError("Synthetic release state is not a dictionary")
        return release

    def api_json(
        self,
        endpoint: str,
        method: str = "GET",
        fields: dict[str, str] | None = None,
        allow_not_found: bool = False,
    ) -> object:
        """Return synthetic responses and record every attempted API call.

        Args:
            endpoint (str): API endpoint path being called.
            method (str): HTTP method of the call.
            fields (dict[str, str] | None): Typed fields sent along with write calls.
            allow_not_found (bool): Unused; kept to mirror the real api_json signature.

        Returns:
            object: Synthetic response for the endpoint, or None for a missing tag or release.

        Raises:
            AssertionError: When the endpoint is unexpected or the state is inconsistent.
            release_tag.ReleaseError: When a synthetic publish failure is triggered.
        """
        self.calls.append((method, endpoint, fields))
        prefix = f"repos/{REPOSITORY}"
        if endpoint == f"{prefix}/commits/{COMMIT}":
            return {"sha": self.commit_sha}
        if endpoint.startswith(f"{prefix}/contents/"):
            path = endpoint.split("/contents/", 1)[1].split("?", 1)[0]
            ref = endpoint.split("?ref=", 1)[1]
            if path == ".eg.yaml":
                content = "project_version_source:\n  file: appinfo/info.xml\n  selector: /info/version\n"
            elif path == "appinfo/info.xml":
                tag = self.previous_tag if ref == PREVIOUS_COMMIT else self.current_tag
                content = f"<info><version>{tag[1:]}</version></info>\n"
            elif path == "CHANGELOG.md":
                content = self.changelog
            else:
                raise AssertionError(f"Unexpected file path: {path}")
            return content_response(content)
        if endpoint == f"{prefix}/git/ref/tags/{self.current_tag}":
            if self.tag_commit is None:
                return None
            if self.tag_type == "tag":
                return {"object": {"sha": ANNOTATED_TAG_SHA, "type": "tag"}}
            return {"object": {"sha": self.tag_commit, "type": "commit"}}
        if endpoint == f"{prefix}/git/tags/{ANNOTATED_TAG_SHA}":
            return {"object": {"sha": self.tag_commit, "type": "commit"}}
        if endpoint == f"{prefix}/releases?per_page=100&page=1":
            return [self.release] if isinstance(self.release, dict) else []
        if endpoint == f"{prefix}/tags?per_page=100&page=1":
            tags = [{"name": name} for name in self.other_tags]
            if self.tag_commit is not None:
                tags.append({"name": self.current_tag})
            return tags
        if endpoint == f"{prefix}/releases" and method == "POST" and fields is not None:
            self.release = {
                "id": 7,
                "tag_name": fields["tag_name"],
                "target_commitish": fields["target_commitish"],
                "name": fields["name"],
                "body": fields["body"],
                "draft": True,
                "prerelease": fields["prerelease"] == "true",
            }
            return dict(self.release)
        if endpoint == f"{prefix}/releases/7" and method == "GET":
            return dict(self.release) if isinstance(self.release, dict) else None
        if (
            endpoint == f"{prefix}/releases/7"
            and method == "PATCH"
            and fields is not None
        ):
            if not isinstance(self.release, dict):
                raise AssertionError("Cannot patch a missing release")
            if fields.get("draft") == "false" and self.fail_publish:
                raise release_tag.ReleaseError("Synthetic publish failure")
            if self.release.get("draft") is True and "tag_name" not in fields:
                self.release["tag_name"] = DETACHED_TAG
            for key, value in fields.items():
                if key in {"draft", "prerelease"}:
                    self.release[key] = value == "true"
                else:
                    self.release[key] = value
            if self.corrupt_draft_tag and fields.get("draft") == "true":
                self.release["tag_name"] = DETACHED_TAG
            if self.corrupt_publish_tag and fields.get("draft") == "false":
                self.release["tag_name"] = DETACHED_TAG
            if fields.get("draft") == "false" and self.corrupt_final:
                self.release["body"] = "corrupted"
            return dict(self.release)
        if endpoint == f"{prefix}/git/refs" and method == "POST" and fields is not None:
            self.tag_commit = fields["sha"]
            self.tag_type = "commit"
            return {
                "ref": fields["ref"],
                "object": {"sha": self.tag_commit, "type": "commit"},
            }
        raise AssertionError(f"Unexpected API call: {method} {endpoint}")


class CommitIdPatternTests(unittest.TestCase):
    """Verify commit ID pattern accepts 40- and 64-character lowercase hex."""

    def test_commit_pattern_accepts_40_and_64_character_ids(self) -> None:
        """Both SHA-1 (40) and SHA-256 (64) lowercase hex IDs are accepted."""
        for commit_id in (COMMIT, COMMIT_256, "a" * 40, "b" * 64, "0" * 40, "f" * 64):
            with self.subTest(commit_id=commit_id):
                self.assertIsNotNone(release_tag.COMMIT_PATTERN.fullmatch(commit_id))

    def test_commit_pattern_rejects_invalid_lengths(self) -> None:
        """Lengths other than 40 or 64 are rejected."""
        for commit_id in ("1" * 39, "1" * 41, "1" * 63, "1" * 65, "", "1" * 20):
            with self.subTest(commit_id=commit_id):
                self.assertIsNone(release_tag.COMMIT_PATTERN.fullmatch(commit_id))

    def test_commit_pattern_rejects_uppercase_and_non_hex(self) -> None:
        """Uppercase letters and non-hexadecimal characters are rejected."""
        for commit_id in (
            "A" * 40,
            "A" * 64,
            "1" * 39 + "G",
            "1" * 63 + "G",
            "g" * 40,
            "g" * 64,
        ):
            with self.subTest(commit_id=commit_id):
                self.assertIsNone(release_tag.COMMIT_PATTERN.fullmatch(commit_id))


class VersionFormatTests(unittest.TestCase):
    """Verify dual-scheme SemVer/PEP 440 handling (EG-DEV-11, VER-01 through VER-05)."""

    def test_development_marker_detection(self) -> None:
        """Both the SemVer '-dev.N' family and PEP 440 '.devN' releases count as development versions."""
        for version, expected in (
            ("1.4.0-dev.0", True),
            ("1.4.0-dev.12", True),
            ("1.4.0-dev", True),
            ("1.4.0", False),
            ("1.4.0-rc.1", False),
            ("1.4.0-alpha", False),
            ("1.4.0.dev0", True),
            ("1.4.0.dev12", True),
            ("1.4.0a1", False),
            ("1.4.0.post1", False),
        ):
            with self.subTest(version=version):
                self.assertEqual(expected, release_tag.version_is_development(version))

    def test_valid_version_tag_variants(self) -> None:
        """Well-formed SemVer and PEP 440 tags parse, including suffixed non-final forms."""
        for tag in (
            TAG,
            "v1.2.3-rc.1",
            "v1.2.3+build.5",
            "v0.0.0",
            "v1.2.3-rc.1+build.5",
            "v2.0.0.dev0",
            "v2.0.0a1",
            "v2.0.0.post1",
            "v2.0.0.dev0+local",
        ):
            with self.subTest(tag=tag):
                self.assertEqual(tag[1:], release_tag.parse_tag(tag))

    def test_invalid_tags_fail(self) -> None:
        """Malformed tags and cores outside the strict three-component contract are rejected."""
        for tag in (
            "1.2.3",
            "v1.2",
            "v1.0",
            "v01.2.3",
            "v1.02.3",
            "v1.2.04",
            "v1.2.3-01",
            "v1.2.3+",
            "v1.2.3-",
            "v1.2.3-alpha..1",
            "v1!2.0.0",
            "v1.2.3.4",
            "v2024.01.15",
            f"v{'1' * release_tag.MAX_VERSION_CHARS}.0.0",
        ):
            with self.subTest(tag=tag):
                with self.assertRaises(release_tag.ReleaseError):
                    release_tag.parse_tag(tag)

    def test_strict_core_rejections_are_actionable(self) -> None:
        """VER-01: cores outside the contract fail with an actionable message naming the core rule."""
        for version in (
            "1.2",
            "1.2.3.4",
            "1!2.0.0",
            "01.2.3",
            "1.02.3",
            "1.2.04",
            "v1.0",
            "2024.01.15",
        ):
            with self.subTest(version=version):
                with self.assertRaises(release_tag.ReleaseError) as caught:
                    release_tag.parse_version_parts(version)
                self.assertIn("MAJOR.MINOR.PATCH", str(caught.exception))

    def test_core_components_retain_numeric_values(self) -> None:
        """VER-01: valid cores keep their numeric MAJOR/MINOR/PATCH values in both syntax families."""
        self.assertEqual((1, 2, 3, None), release_tag.parse_version_parts("1.2.3"))
        self.assertEqual((0, 0, 0, None), release_tag.parse_version_parts("0.0.0"))
        self.assertEqual(
            (2, 0, 0, "-dev.0"), release_tag.parse_version_parts("2.0.0-dev.0")
        )
        self.assertEqual(
            (2, 0, 0, ".dev0"), release_tag.parse_version_parts("2.0.0.dev0")
        )
        self.assertEqual(
            (2, 0, 0, ".dev12"), release_tag.parse_version_parts("2.0.0.dev12")
        )
        with self.assertRaises(release_tag.ReleaseError):
            release_tag.parse_version_parts("01.2.3")

    def test_semver_precedence_sequence(self) -> None:
        """VER-02: prerelease identifiers follow the SemVer precedence specification."""
        versions = [
            "1.0.0-alpha",
            "1.0.0-alpha.1",
            "1.0.0-alpha.beta",
            "1.0.0-beta",
            "1.0.0-beta.2",
            "1.0.0-beta.11",
            "1.0.0-rc.1",
            "1.0.0",
        ]
        for lower, higher in itertools.pairwise(versions):
            with self.subTest(lower=lower, higher=higher):
                self.assertEqual(-1, release_tag.compare_versions(lower, higher))
                self.assertEqual(1, release_tag.compare_versions(higher, lower))
        self.assertEqual(-1, release_tag.compare_versions("1.2.3", "1.3.0"))
        self.assertEqual(1, release_tag.compare_versions("2.0.0", "1.9.9"))
        self.assertEqual(0, release_tag.compare_versions("1.2.3+one", "1.2.3+two"))

    def test_numeric_prerelease_identifiers_compare_numerically(self) -> None:
        """VER-02: multi-digit numeric identifiers order numerically, not lexicographically."""
        self.assertEqual(
            -1, release_tag.compare_versions("2.1.0-dev.2", "2.1.0-dev.10")
        )
        self.assertEqual(1, release_tag.compare_versions("2.1.0-dev.10", "2.1.0-dev.2"))
        self.assertEqual(-1, release_tag.compare_versions("2.1.0-rc.2", "2.1.0-rc.10"))

    def test_mixed_prerelease_identifier_precedence(self) -> None:
        """VER-02: numeric identifiers precede alphanumeric ones; shorter lists precede longer ones."""
        self.assertEqual(-1, release_tag.compare_versions("1.0.0-1", "1.0.0-alpha"))
        self.assertEqual(
            -1, release_tag.compare_versions("1.0.0-alpha", "1.0.0-alpha.1")
        )
        self.assertEqual(
            -1, release_tag.compare_versions("1.0.0-alpha.1", "1.0.0-alpha.beta")
        )

    def test_semver_suffixes_keep_standard_meaning(self) -> None:
        """VER-02: SemVer dev/alpha/rc/build forms parse as non-final; build metadata is ignored for precedence."""
        for version in (
            "2.0.0-dev.0",
            "2.0.0-alpha.1",
            "2.0.0-rc.1",
            "2.0.0+build.5",
            "2.0.0-rc.1+build.5",
        ):
            with self.subTest(version=version):
                self.assertTrue(release_tag.version_is_prerelease(version))
        self.assertEqual(
            0, release_tag.compare_versions("2.0.0-rc.1+build.1", "2.0.0-rc.1+build.2")
        )
        self.assertEqual(
            -1, release_tag.compare_versions("2.0.0-dev.2", "2.0.0-dev.10")
        )
        self.assertEqual(
            (2, 0, 0, "-dev.0"), release_tag.parse_version_parts("2.0.0-dev.0")
        )
        self.assertEqual(
            (2, 0, 0, "-dev.0+build.5"),
            release_tag.parse_version_parts("2.0.0-dev.0+build.5"),
        )

    def test_pep440_suffixes_keep_standard_meaning(self) -> None:
        """VER-03: canonical PEP 440 forms parse as non-final and follow PEP 440 precedence."""
        for version in (
            "2.0.0.dev0",
            "2.0.0.dev12",
            "2.0.0a1",
            "2.0.0b2",
            "2.0.0rc1",
            "2.0.0.post1",
        ):
            with self.subTest(version=version):
                self.assertTrue(release_tag.version_is_prerelease(version))
        self.assertEqual(-1, release_tag.compare_versions("2.0.0.dev2", "2.0.0.dev10"))
        self.assertEqual(1, release_tag.compare_versions("2.0.0.dev10", "2.0.0.dev2"))
        self.assertEqual(-1, release_tag.compare_versions("2.0.0.dev0", "2.0.0a1"))
        self.assertEqual(-1, release_tag.compare_versions("2.0.0a1", "2.0.0b2"))
        self.assertEqual(-1, release_tag.compare_versions("2.0.0b2", "2.0.0rc1"))
        self.assertEqual(-1, release_tag.compare_versions("2.0.0rc1", "2.0.0.post1"))
        self.assertTrue(release_tag.version_is_development("2.0.0.dev0"))
        self.assertEqual(
            (2, 0, 0, ".dev12"), release_tag.parse_version_parts("2.0.0.dev12")
        )

    def test_only_suffixless_versions_are_final(self) -> None:
        """VER-04: only a suffix-less core is final; every suffixed form is non-final."""
        self.assertFalse(release_tag.version_is_prerelease("1.2.3"))
        for version in (
            "1.2.3-dev.0",
            "1.2.3.dev0",
            "1.2.3-rc.1",
            "1.2.3rc1",
            "1.2.3.post1",
            "1.2.3+build.5",
            "1.2.3.dev0+local",
        ):
            with self.subTest(version=version):
                self.assertTrue(release_tag.version_is_prerelease(version))

    def test_cross_scheme_precedence_is_deterministic_and_fail_closed(self) -> None:
        """VER-05: cores compare across schemes, final outranks, undecidable cross-scheme pairs fail closed."""
        self.assertEqual(-1, release_tag.compare_versions("1.9.0.dev0", "1.10.0-dev.0"))
        self.assertEqual(1, release_tag.compare_versions("1.10.0-dev.0", "1.9.0.dev0"))
        self.assertEqual(1, release_tag.compare_versions("1.2.3", "1.2.3-dev.0"))
        self.assertEqual(1, release_tag.compare_versions("1.2.3", "1.2.3.dev0"))
        self.assertEqual(-1, release_tag.compare_versions("1.2.3-dev.0", "1.2.3"))
        self.assertEqual(-1, release_tag.compare_versions("1.2.3.dev0", "1.2.3"))
        self.assertEqual(0, release_tag.compare_versions("1.2.3", "1.2.3"))
        for left, right in (
            ("1.2.3-dev.0", "1.2.3.dev0"),
            ("1.2.3-rc.1", "1.2.3rc1"),
            ("1.2.3+build.5", "1.2.3.dev0+local"),
        ):
            with self.subTest(left=left, right=right):
                with self.assertRaises(release_tag.ReleaseError) as caught:
                    release_tag.compare_versions(left, right)
                self.assertIn("Ambiguous", str(caught.exception))


class MetadataTests(unittest.TestCase):
    """Verify authoritative metadata and changelog note extraction."""

    def test_metadata_validation_accepts_semver_variants(self) -> None:
        """All supported SemVer variants validate across every source."""
        for tag in (TAG, "v1.2.3-rc.1", "v1.2.3+build.5"):
            with self.subTest(tag=tag):
                version = tag[1:]
                release_tag.validate_metadata(
                    tag,
                    version,
                    tag,
                    f"## [{version}] - 2026-12-21",
                )

    def test_metadata_mismatches_fail(self) -> None:
        """Version-file, changelog, and date mismatches are blocking."""
        valid = {
            "tag": TAG,
            "version": "1.2.3",
            "current_version": "1.2.3",
            "changelog": "## [1.2.3] - 2026-12-21",
        }
        invalid_values = (
            ("current_version", "1.2.4"),
            ("changelog", "## [1.2.4] - 2026-12-21"),
            ("changelog", "## [1.2.3] - 2026-02-30"),
            ("changelog", "## [1.2.3] - 2026-12-21\n## [1.2.3] - 2026-12-21"),
        )
        for key, value in invalid_values:
            with self.subTest(key=key, value=value):
                with self.assertRaises(release_tag.ReleaseError):
                    release_tag.validate_metadata(**(valid | {key: value}))

    def test_project_version_reader_and_previous_version_fallback(self) -> None:
        """The declared project source and first-migration changelog fallback agree on versions."""
        config = "project_version_source:\n  file: appinfo/info.xml\n  selector: /info/version\n"
        with patch.object(
            release_tag,
            "read_repository_file",
            side_effect=[config, "<info><version>1.2.3</version></info>\n"],
        ):
            self.assertEqual(
                "1.2.3", release_tag.read_project_version(REPOSITORY, COMMIT)
            )
        with patch.object(
            release_tag, "read_repository_file", side_effect=[config, "<info/>\n"]
        ), self.assertRaises(release_tag.ReleaseError):
            release_tag.read_project_version(REPOSITORY, COMMIT)
        with (
            patch.object(
                release_tag, "read_repository_file_or_none", return_value=None
            ),
            patch.object(
                release_tag,
                "read_repository_file",
                return_value=make_changelog("1.3.0"),
            ),
        ):
            self.assertEqual(
                "1.3.0", release_tag.read_previous_version(REPOSITORY, PREVIOUS_COMMIT)
            )

    def test_release_notes_are_extracted_without_following_sections(self) -> None:
        """Notes stop at the next version heading or link definition."""
        self.assertEqual(
            NOTES, release_tag.extract_release_notes(make_changelog(), "1.2.3")
        )
        oldest = "## [1.0.0] - 2026-01-01\n\n- First entry.\n\n[1.0.0]: https://example.invalid\n"
        self.assertEqual(
            "- First entry.\n", release_tag.extract_release_notes(oldest, "1.0.0")
        )

    def test_empty_or_duplicate_release_notes_fail(self) -> None:
        """Missing, empty, and duplicate version sections are rejected."""
        for changelog in (
            "# Changelog",
            "## [1.2.3] - 2026-12-21\n\n## [1.2.2] - 2026-12-01",
            make_changelog() + "\n## [1.2.3] - 2026-12-22\n",
        ):
            with self.subTest(changelog=changelog):
                with self.assertRaises(release_tag.ReleaseError):
                    release_tag.extract_release_notes(changelog, "1.2.3")


class ApiTests(unittest.TestCase):
    """Verify bounded, sanitized GitHub API and repository-file handling."""

    def test_http_response_parser_reads_status_and_body(self) -> None:
        """The API wrapper parses CRLF and LF responses without exposing headers."""
        for output in (
            'HTTP/2 200\r\ncontent-type: application/json\r\n\r\n{"ok":true}',
            'HTTP/2 200\ncontent-type: application/json\n\n{"ok":true}',
        ):
            with self.subTest(output=output):
                status, body = release_tag.parse_http_response(output)
                self.assertEqual(200, status)
                self.assertEqual({"ok": True}, json.loads(body))
        with self.assertRaises(release_tag.ReleaseError):
            release_tag.parse_http_response("not-http")

    def test_api_json_handles_not_found_and_sanitizes_conflicts(self) -> None:
        """HTTP 404 is optional and errors omit diagnostics and query strings."""
        with patch.object(
            subprocess, "run", return_value=api_result(404, returncode=1)
        ):
            self.assertIsNone(
                release_tag.api_json(
                    "repos/example/project/missing", allow_not_found=True
                )
            )
            with self.assertRaises(release_tag.ReleaseError):
                release_tag.api_json("repos/example/project/missing")
        with patch.object(
            subprocess, "run", return_value=api_result(422, returncode=1)
        ), self.assertRaises(release_tag.ReleaseError) as caught:
            release_tag.api_json(
                "repos/example/project/releases?per_page=100&page=1", method="POST"
            )
        self.assertNotIn("synthetic diagnostic", str(caught.exception))
        self.assertNotIn("per_page", str(caught.exception))

    def test_api_json_rejects_invalid_success_responses(self) -> None:
        """Invalid JSON and nonzero gh exits fail even with an HTTP success status."""
        with patch.object(
            subprocess, "run", return_value=api_result(200, body="not-json")
        ), self.assertRaises(release_tag.ReleaseError):
            release_tag.api_json("repos/example/project")
        with patch.object(
            subprocess, "run", return_value=api_result(200, returncode=1)
        ), self.assertRaises(release_tag.ReleaseError):
            release_tag.api_json("repos/example/project")
        with patch.object(subprocess, "run", return_value=api_result(204, body="")):
            self.assertEqual({}, release_tag.api_json("repos/example/project"))

    def test_api_json_timeouts_and_os_errors_are_sanitized(self) -> None:
        """Resource timeouts and execution errors never expose raw diagnostics."""
        with patch.object(
            subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired(cmd="gh", timeout=30),
        ), self.assertRaises(release_tag.ReleaseError) as caught:
            release_tag.api_json("repos/example/project?secret=query")
        self.assertNotIn("secret=query", str(caught.exception))
        with patch.object(
            subprocess, "run", side_effect=OSError("sensitive diagnostic")
        ), self.assertRaises(release_tag.ReleaseError) as caught:
            release_tag.api_json("repos/example/project")
        self.assertNotIn("sensitive diagnostic", str(caught.exception))

    def test_api_json_passes_typed_fields_and_timeout(self) -> None:
        """Write fields are passed as gh typed fields with a bounded subprocess."""
        with patch.object(subprocess, "run", return_value=api_result(200)) as run:
            release_tag.api_json(
                "repos/example/project/releases",
                method="POST",
                fields={"draft": "false"},
            )
        command = run.call_args.args[0]
        self.assertIn("draft=false", command)
        self.assertEqual(
            release_tag.API_TIMEOUT_SECONDS, run.call_args.kwargs["timeout"]
        )

    def test_repository_file_decoding_and_validation(self) -> None:
        """Repository files are exact-commit, size-bounded base64 UTF-8 inputs."""
        with patch.object(
            release_tag, "api_json", return_value=content_response("v1.2.3\n")
        ):
            self.assertEqual(
                "v1.2.3\n",
                release_tag.read_repository_file(REPOSITORY, ".eg.yaml", COMMIT),
            )
        invalid_responses: tuple[dict[str, object], ...] = (
            {},
            {
                "encoding": "base64",
                "content": "A" * (release_tag.MAX_CONTENT_CHARS + 1),
            },
            {"encoding": "base64", "content": "%%%"},
            {
                "encoding": "base64",
                "content": base64.b64encode(b"\xff").decode("ascii"),
            },
        )
        for response in invalid_responses:
            with self.subTest(response=str(response)[:80]):
                with patch.object(release_tag, "api_json", return_value=response):
                    with self.assertRaises(release_tag.ReleaseError):
                        release_tag.read_repository_file(
                            REPOSITORY, "CHANGELOG.md", COMMIT
                        )

    def test_pagination_is_complete_and_bounded(self) -> None:
        """List helpers follow pages, reject invalid shapes, and cap resources."""
        first_page: list[dict[str, object]] = [{} for _ in range(100)]
        with patch.object(
            release_tag, "api_json", side_effect=[first_page, [make_release()]]
        ) as api:
            release = cast(dict[str, object], release_tag.get_release(REPOSITORY, TAG))
        self.assertEqual(TAG, release["tag_name"])
        self.assertEqual(2, api.call_count)
        with patch.object(release_tag, "api_json", return_value={}):
            with self.assertRaises(release_tag.ReleaseError):
                release_tag.get_paginated(f"repos/{REPOSITORY}/tags")
        with (
            patch.object(release_tag, "MAX_API_PAGES", 1),
            patch.object(release_tag, "api_json", return_value=first_page),
        ):
            with self.assertRaises(release_tag.ReleaseError):
                release_tag.get_paginated(f"repos/{REPOSITORY}/tags")


class TagAndReleaseTests(unittest.TestCase):
    """Verify tag resolution, precedence, and final release health checks."""

    def test_tag_resolution_supports_lightweight_annotated_and_missing(self) -> None:
        """Both tag types resolve to an exact commit and missing tags return None."""
        with patch.object(release_tag, "api_json", return_value=None):
            self.assertIsNone(release_tag.resolve_tag_commit(REPOSITORY, TAG))
        with patch.object(
            release_tag,
            "api_json",
            return_value={"object": {"type": "commit", "sha": COMMIT}},
        ):
            self.assertEqual(COMMIT, release_tag.resolve_tag_commit(REPOSITORY, TAG))
        with patch.object(
            release_tag,
            "api_json",
            side_effect=[
                {"object": {"type": "tag", "sha": ANNOTATED_TAG_SHA}},
                {"object": {"type": "commit", "sha": COMMIT}},
            ],
        ):
            self.assertEqual(COMMIT, release_tag.resolve_tag_commit(REPOSITORY, TAG))

    def test_invalid_tag_responses_fail(self) -> None:
        """Malformed lightweight and annotated tag responses fail closed."""
        invalid_responses: tuple[dict[str, object], ...] = (
            {},
            {"object": {"type": "commit", "sha": "main"}},
            {"object": {"type": "blob", "sha": COMMIT}},
        )
        for response in invalid_responses:
            with self.subTest(response=response):
                with patch.object(release_tag, "api_json", return_value=response):
                    with self.assertRaises(release_tag.ReleaseError):
                        release_tag.resolve_tag_commit(REPOSITORY, TAG)
        with patch.object(
            release_tag,
            "api_json",
            side_effect=[
                {"object": {"type": "tag", "sha": ANNOTATED_TAG_SHA}},
                {"object": {"type": "tag", "sha": ANNOTATED_TAG_SHA}},
            ],
        ), self.assertRaises(release_tag.ReleaseError):
            release_tag.resolve_tag_commit(REPOSITORY, TAG)

    def test_tag_resolution_supports_64_character_commit_ids(self) -> None:
        """Tag resolution accepts 64-character SHA-256 commit IDs."""
        with patch.object(
            release_tag,
            "api_json",
            return_value={"object": {"type": "commit", "sha": COMMIT_256}},
        ):
            self.assertEqual(
                COMMIT_256, release_tag.resolve_tag_commit(REPOSITORY, TAG)
            )
        with patch.object(
            release_tag,
            "api_json",
            side_effect=[
                {"object": {"type": "tag", "sha": ANNOTATED_TAG_SHA_256}},
                {"object": {"type": "commit", "sha": COMMIT_256}},
            ],
        ):
            self.assertEqual(
                COMMIT_256, release_tag.resolve_tag_commit(REPOSITORY, TAG)
            )

    def test_tag_precedence_rejects_same_or_newer_versions(self) -> None:
        """Other version tags must be strictly older; unrelated tags are ignored."""
        with patch.object(
            release_tag,
            "api_json",
            return_value=[{"name": TAG}, {"name": "v1.2.2"}, {"name": "random"}],
        ):
            release_tag.validate_tag_precedence(REPOSITORY, TAG, "1.2.3")
        for name in ("v1.2.4", "v2.0.0"):
            with self.subTest(name=name), patch.object(
                release_tag, "api_json", return_value=[{"name": name}]
            ), self.assertRaises(release_tag.ReleaseError):
                release_tag.validate_tag_precedence(REPOSITORY, TAG, "1.2.3")
        with patch.object(release_tag, "api_json", return_value=[{}]):
            with self.assertRaises(release_tag.ReleaseError):
                release_tag.validate_tag_precedence(REPOSITORY, TAG, "1.2.3")

    def test_tag_precedence_final_outranks_same_core_suffix(self) -> None:
        """VER-05: a plain final release outranks a suffixed version tag with the same core."""
        for name in ("v1.2.3+other", "v1.2.3.dev0"):
            with self.subTest(name=name), patch.object(
                release_tag, "api_json", return_value=[{"name": name}]
            ):
                release_tag.validate_tag_precedence(REPOSITORY, TAG, "1.2.3")

    def test_final_release_health_check(self) -> None:
        """Published identity, target, notes, and prerelease flag are all verified."""
        release_tag.verify_final_release(make_release(draft=False), TAG, COMMIT, NOTES)
        invalid_values = (
            ("tag_name", "v1.2.4"),
            ("name", "other"),
            ("draft", True),
            ("target_commitish", "main"),
            ("body", "stale"),
            ("prerelease", True),
        )
        for key, value in invalid_values:
            with self.subTest(key=key):
                release = make_release(draft=False) | {key: value}
                with self.assertRaises(release_tag.ReleaseError):
                    release_tag.verify_final_release(release, TAG, COMMIT, NOTES)
        with self.assertRaises(release_tag.ReleaseError):
            release_tag.verify_final_release(None, TAG, COMMIT, NOTES)

    def test_publish_refuses_a_detached_draft_before_writing(self) -> None:
        """A placeholder tag blocks publish even if the caller skips prior guards."""
        detached = make_release(tag=DETACHED_TAG, name=TAG)
        with patch.object(release_tag, "api_json") as api:
            with self.assertRaises(release_tag.ReleaseError):
                release_tag.publish_release(REPOSITORY, detached, TAG, COMMIT, NOTES)
        api.assert_not_called()


class AutomaticReleaseTests(unittest.TestCase):
    """Exercise automatic and recovery lifecycles with write negative controls."""

    def run_main(
        self,
        fake: FakeGitHub,
        automatic: bool = False,
        tag: str | None = TAG,
        previous_commit: str | None = PREVIOUS_COMMIT,
        token: str | None = "test-token",
        repository: str = REPOSITORY,
        commit: str = COMMIT,
        release_id: int | None = None,
    ) -> tuple[int, str]:
        """Run the finalize CLI against synthetic state and capture sanitized output.

        Args:
            fake (FakeGitHub): Synthetic repository state routing every API call.
            automatic (bool): Whether to pass the automatic push flag.
            tag (str | None): Explicit tag argument, or None to derive it from the version file.
            previous_commit (str | None): Previous main commit passed for automatic runs.
            token (str | None): GH_TOKEN value, or None to leave the environment without it.
            repository (str): Repository argument passed to the CLI.
            commit (str): Commit argument passed to the CLI.
            release_id (int | None): Release ID argument for manual recovery runs.

        Returns:
            tuple[int, str]: The CLI exit code and the captured stdout text.
        """
        arguments = [
            "release_tag.py",
            "finalize",
            "--repository",
            repository,
            "--commit",
            commit,
        ]
        if automatic:
            arguments.append("--automatic")
            if previous_commit is not None:
                arguments.extend(["--previous-commit", previous_commit])
        elif tag is not None:
            arguments.extend(["--tag", tag])
        if release_id is not None:
            arguments.extend(["--release-id", str(release_id)])
        environment = {"GH_TOKEN": token} if token is not None else {}
        output = io.StringIO()
        with (
            patch.object(release_tag, "api_json", side_effect=fake.api_json),
            patch.object(sys, "argv", arguments),
            patch.dict(os.environ, environment, clear=True),
            redirect_stdout(output),
        ):
            code = release_tag.main()
        return code, output.getvalue()

    def test_recovery_normalizes_draft_then_tags_and_publishes(self) -> None:
        """Recovery fixes target and notes before exact tagging and publishing."""
        fake = FakeGitHub(None, make_release(target="main", body="stale"))
        code, output = self.run_main(fake)
        self.assertEqual(0, code, output)
        self.assertEqual(COMMIT, fake.tag_commit)
        self.assertIs(False, fake.release_state["draft"])
        self.assertEqual(COMMIT, fake.release_state["target_commitish"])
        self.assertEqual(NOTES, fake.release_state["body"])
        self.assertEqual(["PATCH", "POST", "PATCH"], [call[0] for call in fake.writes])
        self.assertEqual({"ref": f"refs/tags/{TAG}", "sha": COMMIT}, fake.writes[1][2])
        self.assertEqual(
            {
                "tag_name": TAG,
                "target_commitish": COMMIT,
                "name": TAG,
                "body": NOTES,
                "draft": "true",
                "prerelease": "false",
            },
            fake.writes[0][2],
        )
        self.assertEqual(
            {
                "tag_name": TAG,
                "target_commitish": COMMIT,
                "name": TAG,
                "body": NOTES,
                "draft": "false",
                "prerelease": "false",
            },
            fake.writes[2][2],
        )

    def test_draft_tag_drift_stops_before_tag_creation(self) -> None:
        """A detached draft response blocks every subsequent write."""
        fake = FakeGitHub(None, make_release(target="main", body="stale"))
        fake.corrupt_draft_tag = True
        code, _ = self.run_main(fake)
        self.assertEqual(1, code)
        self.assertIsNone(fake.tag_commit)
        self.assertEqual(["PATCH"], [call[0] for call in fake.writes])
        self.assertEqual(DETACHED_TAG, fake.release_state["tag_name"])

    def test_publish_tag_drift_fails_immediately(self) -> None:
        """A detached publish response fails before the independent read-back."""
        fake = FakeGitHub(None, make_release())
        fake.corrupt_publish_tag = True
        code, output = self.run_main(fake)
        self.assertEqual(1, code)
        self.assertIn("tag does not match", output)
        self.assertEqual(DETACHED_TAG, fake.release_state["tag_name"])

    def test_release_id_recovery_rebinds_verified_detached_release(self) -> None:
        """Explicit recovery rebinds only the identified, fully matching release."""
        fake = FakeGitHub(COMMIT, make_release(tag=DETACHED_TAG, name=TAG, draft=False))
        code, output = self.run_main(fake, release_id=7)
        self.assertEqual(0, code, output)
        self.assertEqual(TAG, fake.release_state["tag_name"])
        self.assertIs(False, fake.release_state["draft"])
        self.assertEqual(["PATCH"], [call[0] for call in fake.writes])
        fields = cast(dict[str, str], fake.writes[0][2])
        self.assertEqual(TAG, fields["tag_name"])
        self.assertEqual("false", fields["draft"])

    def test_release_id_recovery_negative_controls_never_write(self) -> None:
        """Wrong release state, identity, notes, or tag blocks recovery before PATCH."""
        releases = (
            make_release(target=OTHER_COMMIT, tag=DETACHED_TAG, name=TAG, draft=False),
            make_release(tag=DETACHED_TAG, name="other", draft=False),
            make_release(body="stale", tag=DETACHED_TAG, name=TAG, draft=False),
            make_release(tag=DETACHED_TAG, name=TAG, draft=True),
            make_release(tag="v1.2.4", name=TAG, draft=False),
            make_release(tag=DETACHED_TAG, name=TAG, draft=False, prerelease=True),
            make_release(draft=False),
            None,
        )
        for index, release in enumerate(releases):
            with self.subTest(index=index):
                fake = FakeGitHub(COMMIT, release)
                code, _ = self.run_main(fake, release_id=7)
                self.assertEqual(1, code)
                self.assertEqual([], fake.writes)
        fake = FakeGitHub(None, make_release(tag=DETACHED_TAG, name=TAG, draft=False))
        code, _ = self.run_main(fake, release_id=7)
        self.assertEqual(1, code)
        self.assertEqual([], fake.writes)

    def test_release_id_recovery_verifies_repair_response(self) -> None:
        """A placeholder returned by the repair PATCH fails the recovery."""
        fake = FakeGitHub(COMMIT, make_release(tag=DETACHED_TAG, name=TAG, draft=False))
        fake.corrupt_publish_tag = True
        code, _ = self.run_main(fake, release_id=7)
        self.assertEqual(1, code)
        self.assertEqual(["PATCH"], [call[0] for call in fake.writes])

    def test_automatic_push_creates_and_publishes_release(self) -> None:
        """A version rollover derives its tag and completes without dispatch inputs."""
        fake = FakeGitHub(None, None)
        code, output = self.run_main(fake, automatic=True, tag=None)
        self.assertEqual(0, code, output)
        self.assertEqual(TAG, fake.release_state["tag_name"])
        self.assertIs(False, fake.release_state["draft"])
        self.assertEqual(COMMIT, fake.tag_commit)
        self.assertIn("Release finalized: v1.2.3", output)

    def test_unchanged_automatic_version_skips_without_writes(self) -> None:
        """Ordinary main pushes do not recreate an existing version release."""
        fake = FakeGitHub(None, None, previous_tag=TAG)
        code, output = self.run_main(fake, automatic=True, tag=None)
        self.assertEqual(0, code, output)
        self.assertIn("No release version rollover", output)
        self.assertEqual([], fake.writes)

    def test_non_newer_automatic_version_fails_without_writes(self) -> None:
        """A version older than previous main is a blocking rollover error."""
        fake = FakeGitHub(None, None, previous_tag="v1.2.4")
        code, _ = self.run_main(fake, automatic=True, tag=None)
        self.assertEqual(1, code)
        self.assertEqual([], fake.writes)

    def test_development_version_skips_finalization_without_writes(self) -> None:
        """A -dev.N marker on main never finalizes a release automatically."""
        fake = FakeGitHub(None, None, current_tag="v1.4.0-dev.0", previous_tag="v1.3.0")
        code, output = self.run_main(fake, automatic=True, tag=None)
        self.assertEqual(0, code, output)
        self.assertIn("Development version v1.4.0-dev.0", output)
        self.assertEqual([], fake.writes)

    def test_development_version_not_newer_fails_without_writes(self) -> None:
        """A dev marker without precedence over previous main fails closed."""
        fake = FakeGitHub(None, None, current_tag="v1.3.0-dev.0", previous_tag="v1.3.0")
        code, _ = self.run_main(fake, automatic=True, tag=None)
        self.assertEqual(1, code)
        self.assertEqual([], fake.writes)

    def test_final_version_after_development_finalizes(self) -> None:
        """Stripping the dev suffix rolls over and publishes the release."""
        fake = FakeGitHub(None, None, current_tag="v1.4.0", previous_tag="v1.4.0-dev.0")
        code, output = self.run_main(fake, automatic=True, tag=None)
        self.assertEqual(0, code, output)
        self.assertEqual("v1.4.0", fake.release_state["tag_name"])
        self.assertIs(False, fake.release_state["draft"])

    def test_published_exact_release_is_idempotent(self) -> None:
        """A healthy published release and correct tag require no further writes."""
        fake = FakeGitHub(COMMIT, make_release(draft=False))
        code, _ = self.run_main(fake)
        self.assertEqual(0, code)
        self.assertEqual([], fake.writes)

    def test_existing_correct_tag_is_reused_for_draft(self) -> None:
        """A resumed draft uses its existing exact tag instead of recreating it."""
        fake = FakeGitHub(COMMIT, make_release(target="main", body="stale"))
        code, _ = self.run_main(fake)
        self.assertEqual(0, code)
        self.assertFalse(any(call[1].endswith("/git/refs") for call in fake.writes))
        self.assertEqual(["PATCH", "PATCH"], [call[0] for call in fake.writes])

    def test_existing_annotated_tag_is_idempotent(self) -> None:
        """An annotated tag resolving to the exact commit is accepted."""
        fake = FakeGitHub(COMMIT, make_release(draft=False), tag_type="tag")
        code, _ = self.run_main(fake)
        self.assertEqual(0, code)
        self.assertEqual([], fake.writes)

    def test_conflicting_tag_fails_without_writes(self) -> None:
        """A tag on another commit blocks every write."""
        fake = FakeGitHub(OTHER_COMMIT, make_release())
        code, _ = self.run_main(fake)
        self.assertEqual(1, code)
        self.assertEqual([], fake.writes)

    def test_published_release_with_missing_tag_fails_without_writes(self) -> None:
        """A published release without its tag is not silently repaired."""
        fake = FakeGitHub(None, make_release(draft=False))
        code, _ = self.run_main(fake)
        self.assertEqual(1, code)
        self.assertEqual([], fake.writes)

    def test_unhealthy_published_release_fails_without_writes(self) -> None:
        """A published release with a wrong target cannot be overwritten implicitly."""
        fake = FakeGitHub(COMMIT, make_release(target=OTHER_COMMIT, draft=False))
        code, _ = self.run_main(fake)
        self.assertEqual(1, code)
        self.assertEqual([], fake.writes)

    def test_newer_existing_tag_fails_without_writes(self) -> None:
        """Tag precedence is checked before draft normalization or tag creation."""
        fake = FakeGitHub(None, make_release(), other_tags=["v1.2.4"])
        code, _ = self.run_main(fake)
        self.assertEqual(1, code)
        self.assertEqual([], fake.writes)

    def test_metadata_and_notes_mismatches_fail_without_writes(self) -> None:
        """Metadata mismatches and empty notes block all writes."""
        mismatched = FakeGitHub(None, make_release(), current_tag="v1.2.4")
        empty_notes = FakeGitHub(None, make_release())
        empty_notes.changelog = "## [1.2.3] - 2026-12-21\n"
        for fake in (mismatched, empty_notes):
            with self.subTest(current_tag=fake.current_tag):
                code, _ = self.run_main(fake)
                self.assertEqual(1, code)
                self.assertEqual([], fake.writes)

    def test_missing_token_and_required_arguments_fail_before_api(self) -> None:
        """Missing credentials, recovery tag, and automatic previous SHA fail closed."""
        for kwargs in (
            {"token": None},
            {"tag": None},
            {"automatic": True, "tag": None, "previous_commit": None},
        ):
            with self.subTest(kwargs=kwargs):
                fake = FakeGitHub(None, None)
                code, _ = self.run_main(fake, **kwargs)
                self.assertEqual(1, code)
                self.assertEqual([], fake.calls)

    def test_invalid_repository_and_commits_fail_before_api(self) -> None:
        """Repository and commit allowlists are enforced before any request."""
        for kwargs in (
            {"repository": "invalid"},
            {"commit": "main"},
            {"previous_commit": "main", "automatic": True},
        ):
            with self.subTest(kwargs=kwargs):
                fake = FakeGitHub(None, None)
                code, _ = self.run_main(fake, **kwargs)
                self.assertEqual(1, code)
                self.assertEqual([], fake.calls)

    def test_invalid_commit_lengths_fail_before_api(self) -> None:
        """Commit IDs with lengths other than 40 or 64 fail before any request."""
        for bad_commit in (
            "1" * 39,
            "1" * 41,
            "1" * 63,
            "1" * 65,
            "A" * 40,
            "A" * 64,
            "g" * 40,
        ):
            with self.subTest(commit=bad_commit):
                fake = FakeGitHub(None, None)
                code, _ = self.run_main(fake, commit=bad_commit)
                self.assertEqual(1, code)
                self.assertEqual([], fake.calls)

    def test_invalid_release_id_and_automatic_repair_fail_before_api(self) -> None:
        """Release-ID recovery requires a positive ID and manual dispatch."""
        for kwargs in (
            {"release_id": 0},
            {"automatic": True, "tag": None, "release_id": 7},
        ):
            with self.subTest(kwargs=kwargs):
                fake = FakeGitHub(None, None)
                code, _ = self.run_main(fake, **kwargs)
                self.assertEqual(1, code)
                self.assertEqual([], fake.calls)

    def test_unverified_commit_fails_without_writes(self) -> None:
        """The API must confirm the exact requested commit before file reads."""
        fake = FakeGitHub(None, None)
        fake.commit_sha = OTHER_COMMIT
        code, _ = self.run_main(fake)
        self.assertEqual(1, code)
        self.assertEqual([], fake.writes)

    def test_publish_failure_resumes_without_duplicate_tag(self) -> None:
        """A rerun after publish failure reuses the exact tag and finishes once."""
        fake = FakeGitHub(None, make_release())
        fake.fail_publish = True
        code, _ = self.run_main(fake)
        self.assertEqual(1, code)
        self.assertEqual(COMMIT, fake.tag_commit)
        self.assertIs(True, fake.release_state["draft"])
        fake.fail_publish = False
        code, _ = self.run_main(fake)
        self.assertEqual(0, code)
        tag_posts = [call for call in fake.writes if call[1].endswith("/git/refs")]
        self.assertEqual(1, len(tag_posts))
        self.assertIs(False, fake.release_state["draft"])

    def test_existing_tag_without_release_can_resume(self) -> None:
        """A partial run with an exact tag but no draft can safely recreate the release."""
        fake = FakeGitHub(COMMIT, None)
        code, _ = self.run_main(fake)
        self.assertEqual(0, code)
        self.assertFalse(any(call[1].endswith("/git/refs") for call in fake.writes))
        self.assertIs(False, fake.release_state["draft"])

    def test_suffixed_automatic_version_fails_final_tagging_without_writes(
        self,
    ) -> None:
        """VER-04: a non-final, non-dev version on main is rejected with an actionable error."""
        for current_tag in (
            "v1.2.3-rc.1",
            "v1.2.3rc1",
            "v1.2.3+build.5",
            "v1.2.3.post1",
            "v1.2.3a1",
        ):
            with self.subTest(current_tag=current_tag):
                fake = FakeGitHub(
                    None, None, current_tag=current_tag, previous_tag="v1.2.2"
                )
                code, output = self.run_main(fake, automatic=True, tag=None)
                self.assertEqual(1, code)
                self.assertIn("not final", output)
                self.assertEqual([], fake.writes)

    def test_suffixed_explicit_tag_fails_final_tagging_without_writes(self) -> None:
        """VER-04: an explicit suffixed release tag is rejected with an actionable error."""
        for tag in (
            "v1.2.3-rc.1",
            "v1.2.3rc1",
            "v1.2.3.dev0",
            "v1.2.3.dev0+local",
            "v1.2.3+build.5",
        ):
            with self.subTest(tag=tag):
                fake = FakeGitHub(None, None)
                code, output = self.run_main(fake, tag=tag)
                self.assertEqual(1, code)
                self.assertIn("not final", output)
                self.assertEqual([], fake.writes)

    def test_pep440_development_version_skips_finalization_without_writes(self) -> None:
        """VER-03: a PEP 440 '.devN' marker on main never finalizes a release automatically."""
        fake = FakeGitHub(None, None, current_tag="v1.4.0.dev0", previous_tag="v1.3.0")
        code, output = self.run_main(fake, automatic=True, tag=None)
        self.assertEqual(0, code, output)
        self.assertIn("Development version v1.4.0.dev0", output)
        self.assertEqual([], fake.writes)

    def test_final_version_after_pep440_development_finalizes(self) -> None:
        """VER-05: stripping a PEP 440 dev suffix rolls over and publishes the final release."""
        fake = FakeGitHub(None, None, current_tag="v1.4.0", previous_tag="v1.4.0.dev0")
        code, output = self.run_main(fake, automatic=True, tag=None)
        self.assertEqual(0, code, output)
        self.assertEqual("v1.4.0", fake.release_state["tag_name"])
        self.assertIs(False, fake.release_state["draft"])
        self.assertIs(False, fake.release_state["prerelease"])

    def test_cross_scheme_same_core_rollover_fails_closed_without_writes(self) -> None:
        """VER-05: an undecidable cross-scheme rollover comparison fails closed with an actionable error."""
        fake = FakeGitHub(
            None, None, current_tag="v1.2.3.dev0", previous_tag="v1.2.3-dev.0"
        )
        code, output = self.run_main(fake, automatic=True, tag=None)
        self.assertEqual(1, code)
        self.assertIn("Ambiguous", output)
        self.assertEqual([], fake.writes)

    def test_final_health_failure_is_not_reported_as_success(self) -> None:
        """A corrupted post-publish response produces a failing health check."""
        fake = FakeGitHub(None, make_release())
        fake.corrupt_final = True
        code, output = self.run_main(fake)
        self.assertEqual(1, code)
        self.assertIn("Release error:", output)


class CiWaitTests(unittest.TestCase):
    """Verify exact-head CI waiting, failure, and bounded polling."""

    def test_success_and_pending_then_success(self) -> None:
        """The required check run must succeed on the exact commit."""
        with patch.object(release_tag, "api_json", return_value=check_run_response()):
            release_tag.wait_for_ci(REPOSITORY, COMMIT)
        with (
            patch.object(
                release_tag,
                "api_json",
                side_effect=[
                    check_run_response(status="in_progress", conclusion=None),
                    check_run_response(),
                ],
            ) as api,
            patch.object(time, "sleep") as sleep,
        ):
            release_tag.wait_for_ci(REPOSITORY, COMMIT)
        self.assertEqual(2, api.call_count)
        sleep.assert_called_once_with(release_tag.CI_POLL_SECONDS)

    def test_failed_check_and_invalid_responses_fail(self) -> None:
        """Failed checks and malformed or incomplete API responses are blocking."""
        responses: tuple[object, ...] = (
            check_run_response(conclusion="failure"),
            [],
            {"total_count": 2, "check_runs": [{}]},
        )
        for response in responses:
            with self.subTest(response=response):
                with patch.object(release_tag, "api_json", return_value=response):
                    with self.assertRaises(release_tag.ReleaseError):
                        release_tag.wait_for_ci(REPOSITORY, COMMIT)

    def test_timeout_is_bounded_and_ignores_unrelated_checks(self) -> None:
        """Polling times out when only unrelated or pending checks exist."""
        with (
            patch.object(
                release_tag,
                "api_json",
                return_value=check_run_response(
                    status="queued", conclusion=None, name="other"
                ),
            ),
            patch.object(time, "monotonic", side_effect=[0.0, 0.0, 11.0]),
            patch.object(time, "sleep"),self.assertRaises(release_tag.ReleaseError)
        ):
            release_tag.wait_for_ci(
                REPOSITORY, COMMIT, timeout_seconds=10, poll_seconds=0
            )

    def test_invalid_repository_and_commit_fail(self) -> None:
        """CI wait input allowlists match the finalize guards."""
        for repository, commit in (("invalid", COMMIT), (REPOSITORY, "main")):
            with self.subTest(repository=repository, commit=commit):
                with self.assertRaises(release_tag.ReleaseError):
                    release_tag.wait_for_ci(repository, commit)

    def test_wait_ci_accepts_64_character_commit(self) -> None:
        """CI wait accepts 64-character SHA-256 commit IDs."""
        with patch.object(release_tag, "api_json", return_value=check_run_response()):
            release_tag.wait_for_ci(REPOSITORY, COMMIT_256)

    def test_wait_ci_main_uses_read_only_token(self) -> None:
        """The wait-ci CLI delegates with the repository and exact commit."""
        arguments = [
            "release_tag.py",
            "wait-ci",
            "--repository",
            REPOSITORY,
            "--commit",
            COMMIT,
        ]
        with (
            patch.object(release_tag, "wait_for_ci") as wait,
            patch.object(sys, "argv", arguments),
            patch.dict(os.environ, {"GH_TOKEN": "read-only"}, clear=True),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(0, release_tag.main())
        wait.assert_called_once_with(REPOSITORY, COMMIT)
        with (
            patch.object(release_tag, "wait_for_ci") as wait,
            patch.object(sys, "argv", arguments),
            patch.dict(os.environ, {}, clear=True),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(1, release_tag.main())
        wait.assert_not_called()


class ReleaseWorkflowContractTests(unittest.TestCase):
    """Keep explicit owner approval, least privilege, and test wiring enforceable."""

    def setUp(self) -> None:
        """Read the authoritative release workflow once per contract test."""
        self.workflow = (
            REPOSITORY_ROOT / ".github" / "workflows" / "eg-release-tag.yml"
        ).read_text(encoding="utf-8")

    def test_workflow_triggers_only_explicit_owner_dispatch(self) -> None:
        """Only manual owner dispatch is supported; pushes and pull requests never release."""
        self.assertIn("workflow_dispatch:", self.workflow)
        self.assertNotIn("\n  push:", self.workflow)
        self.assertNotIn("\n  pull_request:", self.workflow)

    def test_workflow_is_pinned_and_default_token_is_read_only(self) -> None:
        """Every action is SHA-pinned and the default token has no write permission."""
        self.assertIn("permissions:\n  contents: read", self.workflow)
        self.assertIn(
            "    permissions:\n      checks: read\n      contents: read", self.workflow
        )
        self.assertNotIn("contents: write", self.workflow)
        action_refs = re.findall(r"uses:\s*(\S+)", self.workflow)
        self.assertEqual(2, len(action_refs))
        for action_ref in action_refs:
            self.assertRegex(action_ref, r"@[0-9a-f]{40}$")

    def test_release_token_is_isolated_to_finalize_step(self) -> None:
        """GITHUB_TOKEN waits for CI and RELEASE_TOKEN is used only afterward."""
        self.assertEqual(1, self.workflow.count("GH_TOKEN: ${{ github.token }}"))
        self.assertEqual(
            1, self.workflow.count("GH_TOKEN: ${{ secrets.RELEASE_TOKEN }}")
        )

    def test_ci_check_name_matches_aggregate_job(self) -> None:
        """The waited check name matches the aggregate job defined in eg-pipeline.yml."""
        ci_workflow = (
            REPOSITORY_ROOT / ".github" / "workflows" / "eg-pipeline.yml"
        ).read_text(encoding="utf-8")
        self.assertIn(f'name: "{release_tag.EG_CHECK_NAME}"', ci_workflow)
        self.assertLess(
            self.workflow.index("GH_TOKEN: ${{ github.token }}"),
            self.workflow.index("GH_TOKEN: ${{ secrets.RELEASE_TOKEN }}"),
        )
        self.assertIn(
            "python3 .github/workflows/tools/release_tag.py wait-ci", self.workflow
        )
        self.assertIn(
            "python3 .github/workflows/tools/release_tag.py finalize", self.workflow
        )

    def test_inputs_and_event_values_pass_through_environment(self) -> None:
        """Run scripts contain no direct expression interpolation."""
        self.assertIn("RELEASE_TAG: ${{ inputs.tag }}", self.workflow)
        self.assertIn("RELEASE_ID: ${{ inputs.release_id }}", self.workflow)
        self.assertEqual(2, self.workflow.count("RELEASE_COMMIT: ${{ inputs.commit }}"))
        scripts = re.findall(
            r"^        run: (?:>-|\|)\n((?:^          .*(?:\n|$))+)",
            self.workflow,
            re.MULTILINE,
        )
        self.assertEqual(2, len(scripts))
        for script in scripts:
            self.assertNotIn("${{", script)
        self.assertNotIn("--automatic", self.workflow)
        self.assertIn(
            'args=(--repository "$RELEASE_REPOSITORY" --commit "$RELEASE_COMMIT" --tag "$RELEASE_TAG")',
            self.workflow,
        )
        self.assertIn('args+=(--release-id "$RELEASE_ID")', self.workflow)

    def test_release_tag_input_description_matches_final_tag_validation(self) -> None:
        """REQ-04: the tag input wording and final-tag validation enforce the same suffix-less contract (EG-DEV-11)."""
        import yaml

        document = yaml.safe_load(self.workflow)
        triggers = document.get("on", document.get(True))
        description = triggers["workflow_dispatch"]["inputs"]["tag"]["description"]
        self.assertIsInstance(description, str)
        self.assertIn("suffix-less", description)
        self.assertIn("vX.Y.Z", description)
        self.assertIn("final", description)
        self.assertNotIn("optional", description)
        suffix_form_examples = {
            "pre-release": ("1.2.3-rc.1", "1.2.3a1"),
            "development": ("1.2.3-dev.0", "1.2.3.dev0"),
            "post-release": ("1.2.3.post1",),
            "local": ("1.2.3+local",),
            "build": ("1.2.3+build.5",),
        }
        for form, examples in suffix_form_examples.items():
            with self.subTest(form=form):
                self.assertIn(form, description)
                for example in examples:
                    self.assertTrue(release_tag.version_is_prerelease(example), example)
        self.assertFalse(release_tag.version_is_prerelease("1.2.3"))

    def test_ci_runs_release_tool_tests(self) -> None:
        """The main CI workflow executes the release tool unit tests."""
        workflow = (
            REPOSITORY_ROOT / ".github" / "workflows" / "eg-pipeline.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("python3 -m unittest discover -s tests -p 'test_*.py'", workflow)


if __name__ == "__main__":
    unittest.main()
