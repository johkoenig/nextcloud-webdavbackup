# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Validate project version syntax and final-release tag contracts (EG-DEV-11).

Usage:
    python3 .github/workflows/tools/check_project_version.py <revision>
"""

import subprocess
import sys
from pathlib import Path

import project_version
import release_tag

REPO_ROOT = Path(__file__).resolve().parents[3]
# Owner decision (2027-01-01): retain the immutable historical tag
# v0.1.0-alpha.1 permanently as a legacy exception; no .eg.yaml deviation.
# Every other non-final tag remains invalid; tag/version identity is enforced.
PERMANENT_NON_FINAL_TAGS = frozenset({"v0.1.0-alpha.1"})


def version_errors(version: str) -> list[str]:
    """Validate one project version in either supported syntax family.

    Args:
        version (str): Project version without a tag prefix.

    Returns:
        list[str]: One error for an invalid version, otherwise an empty list.
    """
    try:
        release_tag.parse_version_parts(version)
    except release_tag.ReleaseError as error:
        return [f"EG-DEV-11: invalid project version {version!r}: {error}"]
    return []


def tag_errors(tag: str, tagged_version: str) -> list[str]:
    """Validate one tag's final-release form and tagged project version.

    Args:
        tag (str): Git tag name, including its leading `v`.
        tagged_version (str): Project version resolved at the tagged commit.

    Returns:
        list[str]: One error per final-release or version-identity violation.
    """
    try:
        version = release_tag.parse_tag(tag)
        prerelease = release_tag.version_is_prerelease(version)
    except release_tag.ReleaseError as error:
        return [f"EG-DEV-11: invalid release tag {tag!r}: {error}"]
    errors: list[str] = []
    if prerelease and tag not in PERMANENT_NON_FINAL_TAGS:
        errors.append(f"EG-DEV-11: non-final version tag {tag!r} is not release-eligible")
    if tagged_version != version:
        errors.append(
            f"EG-DEV-11: tag {tag!r} names {version!r}, but its commit declares {tagged_version!r}"
        )
    return errors


def git_tags(root: Path) -> list[str]:
    """Return all repository tag names.

    Args:
        root (Path): Repository root used for the Git command.

    Returns:
        list[str]: Tag names in Git's sorted output order.

    Raises:
        RuntimeError: When Git cannot list the tags.
    """
    result = subprocess.run(
        ["git", "tag", "--list"],
        capture_output=True,
        text=True,
        cwd=root,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git tag --list failed")
    return result.stdout.splitlines()


def main(argv: list[str] | None = None) -> int:
    """Validate the project version and every tag at one revision.

    Args:
        argv (list[str] | None): One revision argument, defaults to the CLI arguments.

    Returns:
        int: 0 when conforming, 1 on contract findings, 2 on usage or Git errors.
    """
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) != 1:
        print("Usage: check_project_version.py <revision>")
        return 2
    revision = arguments[0]
    try:
        version = project_version.resolve_project_version(REPO_ROOT, rev=revision)
        errors = version_errors(version)
        for tag in git_tags(REPO_ROOT):
            tagged_version = project_version.resolve_project_version(
                REPO_ROOT, rev=tag, config_rev=revision
            )
            errors.extend(tag_errors(tag, tagged_version))
    except (RuntimeError, OSError) as error:
        print(f"ERROR: EG-DEV-11: cannot resolve version contract: {error}")
        return 2
    for finding in errors:
        print(f"ERROR: {finding}")
    if errors:
        return 1
    state = "non-final" if release_tag.version_is_prerelease(version) else "final"
    print(f"Project version {version} and release tags satisfy EG-DEV-11 ({state}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
