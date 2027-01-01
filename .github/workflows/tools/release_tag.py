# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Finalize validated releases on an exact commit with idempotent health checks."""

import argparse
import base64
import binascii
import json
import os
import re
import subprocess
import sys
import time
from datetime import date
from typing import Any, NamedTuple, cast
from urllib.parse import quote

import packaging.version
import project_version
import semver

# Decoded GitHub API JSON body: objects, arrays, scalars, or None for an allowed 404.
JsonBody = dict[str, Any] | list[Any] | str | int | float | bool | None

COMMIT_PATTERN = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
REPOSITORY_PATTERN = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
UNTAGGED_TAG_PATTERN = re.compile(r"untagged-[0-9a-f]{20}")
VERSION_CORE_PATTERN = re.compile(
    r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(.*)"
)
EG_CHECK_NAME = "DEV-50: all checks are green before merge"
CI_TIMEOUT_SECONDS = 600
CI_POLL_SECONDS = 10
API_TIMEOUT_SECONDS = 30
MAX_API_PAGES = 100
MAX_CONTENT_CHARS = 1_400_000
MAX_VERSION_CHARS = 128


class ReleaseError(Exception):
    """Report a fail-closed release validation or GitHub API error."""


class ParsedVersion(NamedTuple):
    """Dual-scheme version parsed under the EG-DEV-11 contract.

    Attributes:
        scheme (str): 'semver', 'pep440', or 'final' for a suffix-less version.
        major (int): MAJOR core component.
        minor (int): MINOR core component.
        patch (int): PATCH core component.
        suffix (str): Everything after the core; empty for a final release.
        semver_key (semver.Version | None): SemVer precedence key when scheme is 'semver'.
        pep440_key (packaging.version.Version | None): PEP 440 precedence key when scheme is 'pep440'.
    """

    scheme: str
    major: int
    minor: int
    patch: int
    suffix: str
    semver_key: semver.Version | None
    pep440_key: packaging.version.Version | None


def _parse_version(version: str) -> ParsedVersion:
    """Parse a version string under the dual-scheme EG-DEV-11 contract.

    The authoritative core is exactly MAJOR.MINOR.PATCH as three canonical
    numeric components (no leading zeroes, no epochs, no extra release
    segments). A suffix-less core is a final release. A suffix starting with
    '-' or '+' is validated as SemVer with the pinned semver library; any
    other suffix is validated as PEP 440 with the pinned packaging library and
    must keep the exact three-component core. Forms valid in both families
    (for example '1.2.3-dev0' or '1.2.3+build.5') are classified as SemVer by
    this deterministic suffix-shape rule.

    Args:
        version (str): Version string without any 'v' prefix.

    Returns:
        ParsedVersion: The parsed version with its scheme and precedence keys.

    Raises:
        ReleaseError: When the version exceeds the size limit, lacks the strict
            three-component core, or is invalid in its detected syntax family.
    """
    if len(version) > MAX_VERSION_CHARS:
        raise ReleaseError("Version exceeds the release input size limit")
    match = VERSION_CORE_PATTERN.fullmatch(version)
    if match is None:
        raise ReleaseError(
            f"Invalid version {version!r}: expected exactly MAJOR.MINOR.PATCH with canonical numeric components"
            " (no leading zeroes, no epoch, no extra release segments)"
        )
    major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))
    suffix = match.group(4)
    if not suffix:
        return ParsedVersion("final", major, minor, patch, "", None, None)
    if suffix[0].isdigit():
        raise ReleaseError(
            f"Invalid version {version!r}: expected exactly MAJOR.MINOR.PATCH with canonical numeric components;"
            " a suffix must start with a separator or letter, not a digit (leading zeroes and extra release"
            " segments are not allowed)"
        )
    if suffix.startswith(("-", "+")):
        try:
            semver_key = semver.Version.parse(version)
        except ValueError as error:
            raise ReleaseError(f"Invalid SemVer version {version!r}") from error
        if (semver_key.major, semver_key.minor, semver_key.patch) != (
            major,
            minor,
            patch,
        ):
            raise ReleaseError(
                f"Invalid SemVer version {version!r}: core components disagree with the strict core"
            )
        return ParsedVersion("semver", major, minor, patch, suffix, semver_key, None)
    try:
        pep440_key = packaging.version.Version(version)
    except packaging.version.InvalidVersion as error:
        raise ReleaseError(f"Invalid PEP 440 version {version!r}") from error
    if pep440_key.epoch != 0 or pep440_key.release != (major, minor, patch):
        raise ReleaseError(
            f"Invalid PEP 440 version {version!r}: expected exactly MAJOR.MINOR.PATCH without epoch or extra release segments"
        )
    return ParsedVersion("pep440", major, minor, patch, suffix, None, pep440_key)


def _tag_version_or_none(tag: str) -> str | None:
    """Return the version of a v-prefixed version tag, or None for unrelated tags.

    Args:
        tag (str): Candidate tag name.

    Returns:
        str | None: The version without the leading 'v', or None when the tag is
            not a v-prefixed well-formed SemVer or PEP 440 version.
    """
    if not tag.startswith("v"):
        return None
    try:
        _parse_version(tag[1:])
    except ReleaseError:
        return None
    return tag[1:]


def parse_tag(tag: str) -> str:
    """Return the version from a well-formed v-prefixed version tag.

    Both SemVer and PEP 440 forms are accepted, including suffixed
    non-final versions; final-release tag eligibility (suffix-less core only)
    is enforced separately by the release flow (EG-DEV-11).

    Args:
        tag (str): Candidate release tag such as 'v1.2.3'.

    Returns:
        str: The version without the leading 'v'.

    Raises:
        ReleaseError: When the tag exceeds the size limit or is not a well-formed
            SemVer or PEP 440 version prefixed with v.
    """
    if len(tag) > MAX_VERSION_CHARS:
        raise ReleaseError("Tag exceeds the release input size limit")
    version = _tag_version_or_none(tag)
    if version is None:
        raise ReleaseError(
            "Tag must be a well-formed SemVer or PEP 440 version prefixed with v"
        )
    return version


def parse_version_parts(version: str) -> tuple[int, int, int, str | None]:
    """Parse a validated version into its core components and suffix.

    Invalid versions are rejected with ReleaseError.

    Args:
        version (str): Version string without any 'v' prefix, in either syntax family.

    Returns:
        tuple[int, int, int, str | None]: Major, minor, and patch numbers plus the
            raw suffix (for example '-rc.1' or '.dev0'), or None for a final release.
    """
    parsed = _parse_version(version)
    return (
        parsed.major,
        parsed.minor,
        parsed.patch,
        parsed.suffix if parsed.suffix else None,
    )


def compare_versions(left: str, right: str) -> int:
    """Compare two versions under the EG-DEV-11 precedence contract.

    The numeric MAJOR.MINOR.PATCH core compares across both syntax families.
    For the same core, a plain final release outranks every suffixed version.
    Two non-final versions of the same family follow that family's standard
    precedence (SemVer ignores build metadata there). Two non-final versions
    of different families with the same core are not ordered by the contract
    and fail closed with an actionable ambiguity error.

    Invalid versions are rejected with ReleaseError.

    Args:
        left (str): First version to compare.
        right (str): Second version to compare.

    Returns:
        int: -1 when left precedes right, 0 when they are equal, 1 when left follows right.

    Raises:
        ReleaseError: When either version is invalid or the comparison is an
            undecidable cross-scheme ambiguity.
    """
    left_parsed = _parse_version(left)
    right_parsed = _parse_version(right)
    left_core = (left_parsed.major, left_parsed.minor, left_parsed.patch)
    right_core = (right_parsed.major, right_parsed.minor, right_parsed.patch)
    if left_core != right_core:
        return -1 if left_core < right_core else 1
    if not left_parsed.suffix and not right_parsed.suffix:
        return 0
    if not left_parsed.suffix:
        return 1
    if not right_parsed.suffix:
        return -1
    if left_parsed.scheme == right_parsed.scheme:
        if left_parsed.scheme == "semver":
            assert (
                left_parsed.semver_key is not None
                and right_parsed.semver_key is not None
            )
            return left_parsed.semver_key.compare(right_parsed.semver_key)
        assert (
            left_parsed.pep440_key is not None and right_parsed.pep440_key is not None
        )
        if left_parsed.pep440_key < right_parsed.pep440_key:
            return -1
        if left_parsed.pep440_key > right_parsed.pep440_key:
            return 1
        return 0
    raise ReleaseError(
        f"Ambiguous version comparison: {left!r} ({left_parsed.scheme}) and {right!r} ({right_parsed.scheme}) share the"
        f" numeric core {left_core[0]}.{left_core[1]}.{left_core[2]} and are both non-final, but use different suffix"
        " syntaxes; use one syntax family per core or compare against a final release (EG-DEV-11)"
    )


def version_is_prerelease(version: str) -> bool:
    """Return whether a version is non-final under EG-DEV-11.

    Every suffix (SemVer pre-release or build metadata, PEP 440 pre/post/dev
    or local segments) makes a version non-final; only a suffix-less
    MAJOR.MINOR.PATCH core is a final release. The result maps to the GitHub
    release prerelease flag.

    Args:
        version (str): Version to inspect.

    Returns:
        bool: True when the version carries any suffix.
    """
    return bool(_parse_version(version).suffix)


def version_is_development(version: str) -> bool:
    """Return whether a version carries a development marker in its syntax family.

    Development versions mark the working state on main between releases
    (EG-DEV-11) and are never finalized into a release by the automatic push
    trigger: the SemVer '-dev.N' prerelease family and PEP 440 '.devN'
    development releases both count.

    Args:
        version (str): Version to inspect.

    Returns:
        bool: True when the version is a development version in its family.
    """
    parsed = _parse_version(version)
    if parsed.scheme == "semver":
        assert parsed.semver_key is not None
        prerelease = parsed.semver_key.prerelease
        return prerelease is not None and prerelease.split(".")[0] == "dev"
    if parsed.scheme == "pep440":
        assert parsed.pep440_key is not None
        return parsed.pep440_key.dev is not None
    return False


def sanitize_endpoint(endpoint: str) -> str:
    """Strip query strings and fragments before including an endpoint in an error.

    Args:
        endpoint (str): Raw API endpoint that may carry a query string or fragment.

    Returns:
        str: The endpoint path without query string or fragment.
    """
    return endpoint.split("?", 1)[0].split("#", 1)[0]


def parse_http_response(output: str) -> tuple[int, str]:
    """Extract the HTTP status and body from gh api --include output.

    Args:
        output (str): Raw gh api stdout including the status line and headers.

    Returns:
        tuple[int, str]: The HTTP status code and the response body after the headers.

    Raises:
        ReleaseError: When the output carries no valid HTTP status line.
    """
    first_line, _, remainder = output.partition("\n")
    match = re.match(r"HTTP/\S+\s+(\d{3})", first_line.strip())
    if not match:
        raise ReleaseError("GitHub API returned no valid HTTP status")
    body = remainder
    for separator in ("\r\n\r\n", "\n\n"):
        if separator in remainder:
            body = remainder.split(separator, 1)[1]
            break
    return int(match.group(1)), body


def api_json(
    endpoint: str,
    method: str = "GET",
    fields: dict[str, str] | None = None,
    allow_not_found: bool = False,
) -> JsonBody:
    """Call the GitHub API without exposing tokens, headers, or raw error logs.

    Args:
        endpoint (str): API endpoint path relative to the GitHub REST root.
        method (str): HTTP method used for the call.
        fields (dict[str, str] | None): Typed fields sent along with write calls.
        allow_not_found (bool): When True, an HTTP 404 response returns None instead of raising.

    Returns:
        JsonBody: The decoded JSON body, an empty dict for an empty body, or None for an allowed 404.

    Raises:
        ReleaseError: On timeouts, execution failures, non-2xx statuses, nonzero gh exits, or invalid JSON.
    """
    command = ["gh", "api", "--include", "--method", method, endpoint]
    for key, value in (fields or {}).items():
        command.extend(["--field", f"{key}={value}"])
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=API_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as error:
        raise ReleaseError(
            f"GitHub API {method} timed out for {sanitize_endpoint(endpoint)}"
        ) from error
    except OSError as error:
        raise ReleaseError(f"Unable to execute gh: {type(error).__name__}") from error
    status, body = parse_http_response(result.stdout)
    if allow_not_found and status == 404:
        return None
    if status < 200 or status >= 300:
        raise ReleaseError(
            f"GitHub API {method} returned HTTP {status} for {sanitize_endpoint(endpoint)}"
        )
    if result.returncode != 0:
        raise ReleaseError(
            f"gh api exited with status {result.returncode} for {sanitize_endpoint(endpoint)}"
        )
    if not body.strip():
        return {}
    try:
        return cast(JsonBody, json.loads(body))
    except json.JSONDecodeError as error:
        raise ReleaseError(
            f"GitHub API returned invalid JSON for {sanitize_endpoint(endpoint)}"
        ) from error


def get_paginated(endpoint: str) -> list[object]:
    """Return a bounded complete list from a paginated GitHub API endpoint.

    Args:
        endpoint (str): List endpoint; per_page and page parameters are appended.

    Returns:
        list[object]: Every item collected from all pages up to the pagination limit.

    Raises:
        ReleaseError: When the pagination limit is exceeded or a page is not a list.
    """
    items: list[object] = []
    page = 1
    while True:
        if page > MAX_API_PAGES:
            raise ReleaseError(
                f"GitHub API pagination limit exceeded for {sanitize_endpoint(endpoint)}"
            )
        response = api_json(f"{endpoint}?per_page=100&page={page}")
        if not isinstance(response, list):
            raise ReleaseError(
                f"GitHub API list has an invalid response for {sanitize_endpoint(endpoint)}"
            )
        items.extend(response)
        if len(response) < 100:
            return items
        page += 1


def decode_repository_file(response: object, path: str) -> str:
    """Decode a size-bounded UTF-8 contents API response.

    Args:
        response (object): Decoded GitHub contents API response.
        path (str): Repository-relative path used in diagnostics.

    Returns:
        str: The decoded UTF-8 content of the file.

    Raises:
        ReleaseError: When the response is unavailable, oversized, or not base64-encoded UTF-8.
    """
    if (
        not isinstance(response, dict)
        or response.get("encoding") != "base64"
        or not isinstance(response.get("content"), str)
    ):
        raise ReleaseError(
            f"Repository file is unavailable at the release commit: {path}"
        )
    content = response["content"]
    if len(content) > MAX_CONTENT_CHARS:
        raise ReleaseError(
            f"Repository file exceeds the release input size limit: {path}"
        )
    compact_content = "".join(content.split())
    try:
        return base64.b64decode(compact_content, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError) as error:
        raise ReleaseError(
            f"Repository file is not valid base64-encoded UTF-8: {path}"
        ) from error


def read_repository_file(repository: str, path: str, commit: str) -> str:
    """Read a size-bounded UTF-8 repository file at the exact release commit.

    Args:
        repository (str): Owner/name repository slug.
        path (str): Repository-relative path of the file to read.
        commit (str): Exact commit SHA to read the file from.

    Returns:
        str: The decoded UTF-8 content of the file.
    """
    endpoint = f"repos/{repository}/contents/{quote(path, safe='/')}?ref={commit}"
    return decode_repository_file(api_json(endpoint), path)


def read_repository_file_or_none(repository: str, path: str, commit: str) -> str | None:
    """Read a repository file, returning None only when it does not exist.

    Args:
        repository (str): Owner/name repository slug.
        path (str): Repository-relative path of the file to read.
        commit (str): Exact commit SHA to read the file from.

    Returns:
        str | None: Decoded file content, or None for an HTTP 404.
    """
    endpoint = f"repos/{repository}/contents/{quote(path, safe='/')}?ref={commit}"
    response = api_json(endpoint, allow_not_found=True)
    if response is None:
        return None
    return decode_repository_file(response, path)


def read_project_version(repository: str, commit: str) -> str:
    """Read the declared consumer project version at an exact commit.

    Args:
        repository (str): Owner/name repository slug.
        commit (str): Exact commit SHA to read.

    Returns:
        str: Project version resolved through `project_version_source`.

    Raises:
        ReleaseError: When the mapping, source file, selector, or version is invalid.
    """
    config = read_repository_file(repository, ".eg.yaml", commit)
    try:
        source_file, _ = project_version.project_version_source(config)
        source = read_repository_file(repository, source_file, commit)
        return project_version.resolve_project_version_text(config, source)
    except RuntimeError as error:
        raise ReleaseError(str(error)) from error


def read_previous_version(repository: str, commit: str) -> str:
    """Read the previous project version, with a changelog-only history fallback.

    Args:
        repository (str): Owner/name repository slug.
        commit (str): Exact previous main commit SHA.

    Returns:
        str: Normalized previous project version without a leading `v`.

    Raises:
        ReleaseError: When neither the declared source nor changelog is usable.
    """
    config = read_repository_file_or_none(repository, ".eg.yaml", commit)
    if config is not None:
        return read_project_version(repository, commit)
    changelog = read_repository_file(repository, "CHANGELOG.md", commit)
    headings = re.findall(
        r"^## \[v?(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?)\] - \d{4}-\d{2}-\d{2}$",
        changelog,
        re.MULTILINE,
    )
    if not headings:
        raise ReleaseError(
            "Previous commit has neither project_version_source nor a release heading in CHANGELOG.md"
        )
    return parse_tag(f"v{headings[0]}")


def validate_metadata(
    tag: str, version: str, current_version: str, changelog: str
) -> None:
    """Require the tag, declared project version, and changelog to agree.

    Args:
        tag (str): Requested release tag.
        version (str): Version derived from the tag.
        current_version (str): Version resolved from `project_version_source`.
        changelog (str): Content of CHANGELOG.md at the release commit.

    Raises:
        ReleaseError: When the project version or changelog disagrees with the tag.
    """
    normalized = current_version.strip()
    if normalized.startswith(("v", "V")):
        normalized = normalized[1:]
    if version != normalized:
        raise ReleaseError(
            f"project version {current_version!r} does not match requested tag {tag!r}"
        )
    headings = re.findall(
        rf"^## \[{re.escape(version)}\] - (\d{{4}}-\d{{2}}-\d{{2}})$",
        changelog,
        re.MULTILINE,
    )
    if len(headings) != 1:
        raise ReleaseError(
            "Changelog must contain exactly one heading for the requested version"
        )
    try:
        date.fromisoformat(headings[0])
    except ValueError as error:
        raise ReleaseError("Changelog release heading has an invalid date") from error


def extract_release_notes(changelog: str, version: str) -> str:
    """Extract the non-empty notes between a version heading and the next section.

    Args:
        changelog (str): Content of CHANGELOG.md at the release commit.
        version (str): Version whose notes are extracted.

    Returns:
        str: The release notes text with a single trailing newline.

    Raises:
        ReleaseError: When the version heading is missing or duplicated, or the notes are empty.
    """
    lines = changelog.splitlines()
    heading_pattern = re.compile(
        rf"^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}$"
    )
    headings = [
        index for index, line in enumerate(lines) if heading_pattern.fullmatch(line)
    ]
    if len(headings) != 1:
        raise ReleaseError(
            "Changelog must contain exactly one heading for the requested version"
        )
    notes_lines: list[str] = []
    for line in lines[headings[0] + 1 :]:
        if line.startswith("## ") or re.match(r"^\[[^]]+\]:", line):
            break
        notes_lines.append(line)
    notes = "\n".join(notes_lines).strip()
    if not notes:
        raise ReleaseError("Changelog release notes are empty")
    return notes + "\n"


def resolve_tag_commit(repository: str, tag: str) -> str | None:
    """Resolve a lightweight or annotated tag to its commit, if it exists.

    Args:
        repository (str): Owner/name repository slug.
        tag (str): Tag name to resolve.

    Returns:
        str | None: The commit SHA the tag points to, or None when the tag does not exist.

    Raises:
        ReleaseError: When the tag reference is malformed or does not resolve to a commit.
    """
    endpoint = f"repos/{repository}/git/ref/tags/{quote(tag, safe='')}"
    response = api_json(endpoint, allow_not_found=True)
    if response is None:
        return None
    if not isinstance(response, dict) or not isinstance(response.get("object"), dict):
        raise ReleaseError("Tag reference has an invalid response")
    tag_object = response["object"]
    object_type = tag_object.get("type")
    object_sha = tag_object.get("sha")
    if (
        object_type == "commit"
        and isinstance(object_sha, str)
        and COMMIT_PATTERN.fullmatch(object_sha)
    ):
        return object_sha
    if (
        object_type != "tag"
        or not isinstance(object_sha, str)
        or not COMMIT_PATTERN.fullmatch(object_sha)
    ):
        raise ReleaseError("Tag reference does not resolve to a commit")
    tag_response = api_json(f"repos/{repository}/git/tags/{object_sha}")
    if not isinstance(tag_response, dict) or not isinstance(
        tag_response.get("object"), dict
    ):
        raise ReleaseError("Annotated tag has an invalid response")
    commit_object = tag_response["object"]
    commit_sha = commit_object.get("sha")
    if (
        commit_object.get("type") != "commit"
        or not isinstance(commit_sha, str)
        or not COMMIT_PATTERN.fullmatch(commit_sha)
    ):
        raise ReleaseError("Annotated tag does not resolve directly to a commit")
    return commit_sha


def get_release(repository: str, tag: str) -> dict[str, Any] | None:
    """Find a published or draft release through the authorized release list.

    Args:
        repository (str): Owner/name repository slug.
        tag (str): Tag name whose release is looked up.

    Returns:
        dict[str, Any] | None: The matching release dictionary, or None when no release carries the tag.
    """
    for release in get_paginated(f"repos/{repository}/releases"):
        if isinstance(release, dict) and release.get("tag_name") == tag:
            return release
    return None


def validate_tag_precedence(repository: str, tag: str, version: str) -> None:
    """Require the candidate version to be newer than every other version tag.

    Args:
        repository (str): Owner/name repository slug.
        tag (str): Candidate release tag, skipped during the comparison.
        version (str): Version that must outrank every other version tag.

    Raises:
        ReleaseError: When the tag list is malformed, another version tag is the
            same or newer, or a comparison is an undecidable cross-scheme ambiguity.
    """
    for item in get_paginated(f"repos/{repository}/tags"):
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            raise ReleaseError("GitHub tag list has an invalid response")
        name = item["name"]
        if name == tag:
            continue
        other_version = _tag_version_or_none(name)
        if other_version is None:
            continue
        if compare_versions(version, other_version) <= 0:
            raise ReleaseError(f"Release {tag} is not newer than existing tag {name}")


def create_tag(repository: str, tag: str, commit: str) -> None:
    """Create a lightweight tag directly on the validated release commit.

    Args:
        repository (str): Owner/name repository slug.
        tag (str): Tag name to create.
        commit (str): Exact commit SHA the new tag must point to.
    """
    api_json(
        f"repos/{repository}/git/refs",
        method="POST",
        fields={"ref": f"refs/tags/{tag}", "sha": commit},
    )


def release_fields(tag: str, commit: str, notes: str, draft: bool) -> dict[str, str]:
    """Build a complete authoritative release PATCH or create payload.

    Args:
        tag (str): Release tag used as the release name.
        commit (str): Exact commit SHA the release targets.
        notes (str): Release notes taken from the changelog.
        draft (bool): Whether the release remains a draft.

    Returns:
        dict[str, str]: Typed gh field pairs describing the authoritative release state.
    """
    version = parse_tag(tag)
    return {
        "tag_name": tag,
        "target_commitish": commit,
        "name": tag,
        "body": notes,
        "draft": "true" if draft else "false",
        "prerelease": "true" if version_is_prerelease(version) else "false",
    }


def verify_release_state(
    release: object, tag: str, commit: str, notes: str, expected_draft: bool
) -> None:
    """Verify every authoritative release field after a write or read-back.

    Args:
        release (object): Release response to verify.
        tag (str): Expected tag name and release name.
        commit (str): Expected exact target commit SHA.
        notes (str): Expected release notes.
        expected_draft (bool): Expected draft state of the release.

    Raises:
        ReleaseError: When any authoritative field is missing or differs from the expected state.
    """
    if not isinstance(release, dict):
        raise ReleaseError("GitHub release response is missing or invalid")
    if release.get("tag_name") != tag:
        raise ReleaseError("GitHub release tag does not match the requested tag")
    if release.get("name") != tag:
        raise ReleaseError("GitHub release name does not match the requested tag")
    if release.get("draft") is not expected_draft:
        raise ReleaseError(
            "GitHub release draft state does not match the requested state"
        )
    if release.get("target_commitish") != commit:
        raise ReleaseError("GitHub release does not target the exact release commit")
    if release.get("body") != notes:
        raise ReleaseError("GitHub release notes do not match the changelog")
    expected_prerelease = version_is_prerelease(parse_tag(tag))
    if bool(release.get("prerelease")) != expected_prerelease:
        raise ReleaseError("GitHub release prerelease flag does not match the version")


def create_or_update_draft(
    repository: str, tag: str, commit: str, notes: str, release: object
) -> dict[str, object]:
    """Create or normalize a draft and verify its tag before any subsequent write.

    Args:
        repository (str): Owner/name repository slug.
        tag (str): Release tag for the draft.
        commit (str): Exact commit SHA the draft targets.
        notes (str): Release notes for the draft.
        release (object): Existing release to normalize, or None to create a new draft.

    Returns:
        dict[str, object]: The verified draft release response.

    Raises:
        ReleaseError: When the draft cannot be created, normalized, or verified.
    """
    fields = release_fields(tag, commit, notes, draft=True)
    if release is None:
        response = api_json(
            f"repos/{repository}/releases", method="POST", fields=fields
        )
    else:
        if not isinstance(release, dict) or not isinstance(release.get("id"), int):
            raise ReleaseError("GitHub draft release has an invalid response")
        response = api_json(
            f"repos/{repository}/releases/{release['id']}",
            method="PATCH",
            fields=fields,
        )
    if not isinstance(response, dict) or not isinstance(response.get("id"), int):
        raise ReleaseError("GitHub draft release could not be created or normalized")
    verify_release_state(response, tag, commit, notes, expected_draft=True)
    return response


def publish_release(
    repository: str, release: dict[str, object], tag: str, commit: str, notes: str
) -> None:
    """Publish only a verified attached draft and verify the returned identity.

    Args:
        repository (str): Owner/name repository slug.
        release (dict[str, object]): Verified draft release to publish.
        tag (str): Release tag that must stay attached to the release.
        commit (str): Exact commit SHA the release targets.
        notes (str): Release notes that must be preserved.

    Raises:
        ReleaseError: When the draft fails verification, has no valid ID, or the publish response is invalid.
    """
    verify_release_state(release, tag, commit, notes, expected_draft=True)
    release_id = release.get("id")
    if not isinstance(release_id, int):
        raise ReleaseError("GitHub draft release has no valid ID")
    response = api_json(
        f"repos/{repository}/releases/{release_id}",
        method="PATCH",
        fields=release_fields(tag, commit, notes, draft=False),
    )
    if not isinstance(response, dict) or not isinstance(response.get("id"), int):
        raise ReleaseError("GitHub release could not be published")
    verify_release_state(response, tag, commit, notes, expected_draft=False)


def verify_final_release(release: object, tag: str, commit: str, notes: str) -> None:
    """Verify published release identity, exact target, notes, and prerelease flag.

    Args:
        release (object): Published release response to verify.
        tag (str): Expected tag name and release name.
        commit (str): Expected exact target commit SHA.
        notes (str): Expected release notes.

    Raises:
        ReleaseError: When the release is missing or any authoritative field differs.
    """
    if not isinstance(release, dict):
        raise ReleaseError("GitHub release is missing after finalization")
    verify_release_state(release, tag, commit, notes, expected_draft=False)


def repair_detached_release(
    repository: str, release_id: int, tag: str, commit: str, notes: str
) -> None:
    """Rebind one explicitly identified published placeholder release after strict guards.

    Args:
        repository (str): Owner/name repository slug.
        release_id (int): Numeric ID of the detached placeholder release.
        tag (str): Release tag to rebind onto the placeholder release.
        commit (str): Exact commit SHA the release must target.
        notes (str): Release notes the placeholder must already carry.

    Raises:
        ReleaseError: When any recovery guard fails or the rebound release cannot be verified.
    """
    if resolve_tag_commit(repository, tag) != commit:
        raise ReleaseError("Release-ID recovery requires the exact existing tag")
    if get_release(repository, tag) is not None:
        raise ReleaseError(
            "Release-ID recovery requires no release attached to the requested tag"
        )
    release = api_json(f"repos/{repository}/releases/{release_id}")
    if not isinstance(release, dict) or release.get("id") != release_id:
        raise ReleaseError("Recovery release ID could not be verified")
    if release.get("draft") is not False:
        raise ReleaseError("Release-ID recovery requires a published detached release")
    detached_tag = release.get("tag_name")
    if not isinstance(detached_tag, str) or not UNTAGGED_TAG_PATTERN.fullmatch(
        detached_tag
    ):
        raise ReleaseError("Release-ID recovery requires an untagged placeholder")
    if release.get("name") != tag:
        raise ReleaseError("Detached release name does not match the requested tag")
    if release.get("target_commitish") != commit:
        raise ReleaseError("Detached release does not target the exact release commit")
    if release.get("body") != notes:
        raise ReleaseError("Detached release notes do not match the changelog")
    expected_prerelease = version_is_prerelease(parse_tag(tag))
    if bool(release.get("prerelease")) != expected_prerelease:
        raise ReleaseError(
            "Detached release prerelease flag does not match the version"
        )

    response = api_json(
        f"repos/{repository}/releases/{release_id}",
        method="PATCH",
        fields=release_fields(tag, commit, notes, draft=False),
    )
    if not isinstance(response, dict) or not isinstance(response.get("id"), int):
        raise ReleaseError("Detached release could not be rebound")
    verify_final_release(response, tag, commit, notes)
    if resolve_tag_commit(repository, tag) != commit:
        raise ReleaseError("Final tag verification failed")
    verify_final_release(get_release(repository, tag), tag, commit, notes)


def run_automatic_release(
    repository: str,
    tag: str | None,
    commit: str,
    previous_commit: str | None,
    automatic: bool,
    release_id: int | None = None,
) -> str | None:
    """Guard, normalize, tag, publish, and verify one exact-commit release.

    Args:
        repository (str): Owner/name repository slug.
        tag (str | None): Requested release tag; derived from `project_version_source` when omitted.
        commit (str): Exact commit SHA to finalize.
        previous_commit (str | None): Previous main commit used for automatic rollover comparisons.
        automatic (bool): Whether the run is triggered by a push to main.
        release_id (int | None): Numeric release ID for manual detached-release recovery.

    Returns:
        str | None: The finalized tag, or None when no rollover or finalization happened.

    Raises:
        ReleaseError: When any input guard, metadata check, or release health check fails.
    """
    if not REPOSITORY_PATTERN.fullmatch(repository):
        raise ReleaseError("Repository must use the owner/name form")
    if not COMMIT_PATTERN.fullmatch(commit):
        raise ReleaseError("Commit must be a full 40- or 64-character lowercase SHA")
    if automatic and not previous_commit:
        raise ReleaseError("Automatic finalization requires the previous main commit")
    if automatic and release_id is not None:
        raise ReleaseError("Release-ID recovery is only available for manual recovery")
    if release_id is not None and (type(release_id) is not int or release_id <= 0):
        raise ReleaseError("Release ID must be a positive integer")
    if not automatic and not tag:
        raise ReleaseError("Recovery finalization requires an explicit tag")
    if previous_commit and not COMMIT_PATTERN.fullmatch(previous_commit):
        raise ReleaseError(
            "Previous commit must be a full 40- or 64-character lowercase SHA"
        )

    commit_response = api_json(f"repos/{repository}/commits/{commit}")
    if not isinstance(commit_response, dict) or commit_response.get("sha") != commit:
        raise ReleaseError("Requested release commit could not be verified")

    current_version = read_project_version(repository, commit)
    if not tag:
        tag = f"v{current_version}"
    version = parse_tag(tag)

    if automatic:
        # The input guard above rejects automatic runs without a previous commit.
        assert previous_commit is not None
        previous_version = parse_tag(
            f"v{read_previous_version(repository, previous_commit)}"
        )
        if version == previous_version:
            return None
        if compare_versions(version, previous_version) <= 0:
            raise ReleaseError(
                "Release version must be newer than the previous main version"
            )
        if version_is_development(version):
            print(f"Development version {tag} on main; skipping release finalization.")
            return None

    if version_is_prerelease(version):
        raise ReleaseError(
            f"Release tag {tag!r} is not final: only a suffix-less MAJOR.MINOR.PATCH version is tag-eligible"
            " (EG-DEV-11); remove the suffix for a final release or keep developing with a dev marker"
        )

    changelog = read_repository_file(repository, "CHANGELOG.md", commit)
    validate_metadata(tag, version, current_version, changelog)

    notes = extract_release_notes(changelog, version)
    existing_commit = resolve_tag_commit(repository, tag)
    if existing_commit is not None and existing_commit != commit:
        raise ReleaseError("Existing tag points to a different commit")
    release = get_release(repository, tag)
    if release is not None and not isinstance(release, dict):
        raise ReleaseError("GitHub release has an invalid response")
    validate_tag_precedence(repository, tag, version)

    if release_id is not None:
        repair_detached_release(repository, release_id, tag, commit, notes)
        return tag

    if isinstance(release, dict) and release.get("draft") is False:
        if existing_commit is None:
            raise ReleaseError("Published release exists but its tag is missing")
        verify_final_release(release, tag, commit, notes)
        return tag

    draft = create_or_update_draft(repository, tag, commit, notes, release)
    if existing_commit is None:
        create_tag(repository, tag, commit)
    if resolve_tag_commit(repository, tag) != commit:
        raise ReleaseError(
            "Release tag could not be verified at the exact release commit"
        )
    publish_release(repository, draft, tag, commit, notes)
    if resolve_tag_commit(repository, tag) != commit:
        raise ReleaseError("Final tag verification failed")
    verify_final_release(get_release(repository, tag), tag, commit, notes)
    return tag


def wait_for_ci(
    repository: str,
    commit: str,
    timeout_seconds: int = CI_TIMEOUT_SECONDS,
    poll_seconds: int = CI_POLL_SECONDS,
) -> None:
    """Wait a bounded time for the required check run on the exact commit.

    Args:
        repository (str): Owner/name repository slug.
        commit (str): Exact commit SHA whose check runs are polled.
        timeout_seconds (int): Maximum number of seconds to wait before failing.
        poll_seconds (int): Number of seconds to sleep between two polls.

    Raises:
        ReleaseError: When the inputs are invalid, a response is malformed, the check fails, or the wait times out.
    """
    if not REPOSITORY_PATTERN.fullmatch(repository):
        raise ReleaseError("Repository must use the owner/name form")
    if not COMMIT_PATTERN.fullmatch(commit):
        raise ReleaseError("Commit must be a full 40- or 64-character lowercase SHA")
    deadline = time.monotonic() + timeout_seconds
    while True:
        response = api_json(
            f"repos/{repository}/commits/{commit}/check-runs?per_page=100"
        )
        if not isinstance(response, dict) or not isinstance(
            response.get("check_runs"), list
        ):
            raise ReleaseError("CI check-run response has an invalid shape")
        runs = response["check_runs"]
        if response.get("total_count") != len(runs):
            raise ReleaseError("CI check-run response is incomplete")
        matching = [
            run
            for run in runs
            if isinstance(run, dict) and run.get("name") == EG_CHECK_NAME
        ]
        if matching:
            latest = max(matching, key=lambda run: run.get("id", 0))
            if latest.get("status") == "completed":
                conclusion = latest.get("conclusion")
                if conclusion == "success":
                    return
                raise ReleaseError(
                    f"Main CI did not succeed for {commit}: {conclusion}"
                )
        if time.monotonic() >= deadline:
            raise ReleaseError(f"Timed out waiting for main CI on {commit}")
        time.sleep(poll_seconds)


def require_token(mode: str) -> None:
    """Require the token appropriate for the read-only or finalize step.

    Args:
        mode (str): CLI subcommand name, either 'wait-ci' or 'finalize'.

    Raises:
        ReleaseError: When GH_TOKEN is unset for the requested mode.
    """
    if os.environ.get("GH_TOKEN"):
        return
    if mode == "finalize":
        raise ReleaseError("RELEASE_TOKEN is required in Actions secrets")
    raise ReleaseError("GITHUB_TOKEN is required for the CI wait")


def main() -> int:
    """Run a CI wait or automatic release finalization with sanitized errors.

    Returns:
        int: 0 on success, 1 on a handled release error.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="mode", required=True)
    wait_parser = subparsers.add_parser("wait-ci")
    wait_parser.add_argument("--repository", required=True)
    wait_parser.add_argument("--commit", required=True)
    finalize_parser = subparsers.add_parser("finalize")
    finalize_parser.add_argument("--repository", required=True)
    finalize_parser.add_argument("--commit", required=True)
    finalize_parser.add_argument("--tag")
    finalize_parser.add_argument("--previous-commit")
    finalize_parser.add_argument("--release-id", type=int)
    finalize_parser.add_argument("--automatic", action="store_true")
    arguments = parser.parse_args()
    try:
        require_token(arguments.mode)
        if arguments.mode == "wait-ci":
            wait_for_ci(arguments.repository, arguments.commit)
            print(f"Main CI verified: {arguments.commit}")
            return 0
        tag = run_automatic_release(
            arguments.repository,
            arguments.tag,
            arguments.commit,
            arguments.previous_commit,
            arguments.automatic,
            arguments.release_id,
        )
        if tag is None:
            print("No release version rollover; skipping finalization.")
        else:
            print(f"Release finalized: {tag} at {arguments.commit}")
        return 0
    except ReleaseError as error:
        print(f"Release error: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
