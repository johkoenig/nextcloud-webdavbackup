# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors
"""Enforce version history integrity between base and head of a pull request (EG-DEV-12).

For every pull request the head version from `project_version_source` must never be lower than
the base version, including when the base carries a development version: a
version number must never decrease. When the pull request base carries a stable
version, the head must additionally carry a newer prerelease version, so work
continues directly with the next dev version after a release instead of merging
an unchanged or another stable version. A non-final base keeps the established
dev-to-dev and dev-to-stable release paths as long as the head is not lower.

Both syntax families are supported according to the EG-DEV-11 contract: the
numeric core compares across SemVer and PEP 440, a plain final release outranks
every suffixed version of the same core, and suffix precedence within one
family follows that family's standard. A cross-family suffix comparison that
core and final state do not decide fails closed with an actionable ambiguity
error. Parsing and comparison are shared with release_tag.py. The head's declared
source mapping is used for both revisions so a base predating that mapping remains
comparable without falling back to the guidelines pin.

Unique and strictly ascending releases are enforced at tagging time by
release_tag.py; this check covers the pull-request base/head comparison.

Usage:
    python3 .github/workflows/tools/check_version_history.py <base-sha> <head-sha>
"""

import sys
from pathlib import Path

import project_version
import release_tag

REPO_ROOT = (
    Path(__file__).resolve().parents[3]
)  # .github/workflows/tools/<file>.py -> repository root


def rollover_errors(base_version: str, head_version: str) -> list[str]:
    """Return errors when the head version violates version history integrity (EG-DEV-12).

    The head version must never be lower than the base version, including when
    the base carries a development version: a version number must never
    decrease. When the pull request base carries a stable version, the head
    must additionally carry a newer prerelease version: after a release, work
    continues directly with the next dev version. An unchanged stable head,
    another stable head, or a head that is not newer fails. A non-final base
    keeps the established dev-to-dev and dev-to-stable release paths as long as
    the head is not lower than the base.

    Both SemVer and PEP 440 versions are compared with the shared dual-scheme
    precedence of release_tag.py: the numeric core across both families, final
    outranking suffixed versions of the same core, and family-standard suffix
    precedence. Undecidable cross-family suffix comparisons fail closed with an
    ambiguity error.

    Args:
        base_version (str): Current project version at the pull request base.
        head_version (str): Current project version at the pull request head.

    Returns:
        list[str]: One error message per rollover or version-reduction violation,
            empty when the rollover is valid.
    """
    try:
        comparison = release_tag.compare_versions(head_version, base_version)
        base_is_prerelease = release_tag.version_is_prerelease(base_version)
        head_is_prerelease = release_tag.version_is_prerelease(head_version)
    except release_tag.ReleaseError as error:
        return [
            f"invalid version or ambiguous version comparison for the history check: {error}"
        ]
    if comparison < 0:
        return [
            (f"Project head version {head_version!r} is lower than base version {base_version!r}. "
            f"Version numbers must never decrease (EG-DEV-12).")
        ]
    if base_is_prerelease:
        return []
    if not head_is_prerelease or comparison <= 0:
        return [
            (f"Project base version {base_version!r} is stable, but head version {head_version!r} is not a newer "
            f"prerelease. After a release, work continues directly with the next dev version "
            f"(EG-DEV-11, EG-DEV-12): set the declared project version to the next dev version (for example a patch dev bump).")
        ]
    return []


def main() -> int:
    """Check version history integrity between base and head of a pull request.

    Returns:
        int: 0 when the version rollover and never-reduce comparison are valid,
            1 on rollover errors, 2 on usage or git errors.
    """
    if len(sys.argv) != 3:
        print("Usage: check_version_history.py <base-sha> <head-sha>")
        return 2
    base, head = sys.argv[1], sys.argv[2]
    try:
        head_version = project_version.resolve_project_version(REPO_ROOT, rev=head)
        base_version = project_version.resolve_project_version(REPO_ROOT, rev=base, config_rev=head)
    except RuntimeError as git_error:
        print(f"ERROR: git failed: {git_error}")
        return 2
    errors = rollover_errors(base_version, head_version)
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        return 1
    print(
        f"Version history integrity check passed (base {base_version}, head {head_version}, EG-DEV-12)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
