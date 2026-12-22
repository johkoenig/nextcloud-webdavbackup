# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Changelog structure check (EG-DOC-08, Keep a Changelog).

Verifies that CHANGELOG.md follows Keep a Changelog: an Unreleased section
with the six categories (Added, Changed, Deprecated, Removed, Fixed, Security)
and release sections newest first under version-tag headings. Pre-release
version headings such as "## [0.1.0-alpha.1]" are accepted (SemVer); ordering
compares the numeric core, so a pre-release and its final release compare
equal — full SemVer precedence between them is not verified.

Adapted from johkoenig/engineering-guidelines (MIT): the version heading
pattern accepts an optional pre-release suffix. See THIRD-PARTY-LICENSES.md.

Usage:
    python3 tools/check_changelog.py
"""

import re
import sys

CHANGELOG = "CHANGELOG.md"
CATEGORIES = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")
VERSION_HEADING = re.compile(r"^## \[(\d+)\.(\d+)\.(\d+)(?:-[0-9A-Za-z.-]+)?\]", re.MULTILINE)


def changelog_errors(content: str) -> list[str]:
    """Return Keep-a-Changelog structure errors for a changelog document."""
    errors = []
    unreleased = re.search(r"^## \[?Unreleased\]?", content, re.MULTILINE)
    if not unreleased:
        errors.append("missing '## [Unreleased]' heading (EG-DOC-08)")
    else:
        first_release = VERSION_HEADING.search(content)
        section_end = first_release.start() if first_release else len(content)
        section = content[unreleased.end() : section_end]
        for category in CATEGORIES:
            if not re.search(rf"^### {category}\s*$", section, re.MULTILINE):
                errors.append(f"Unreleased section misses category '### {category}' (EG-DOC-08)")
    versions = [(int(major), int(minor), int(patch)) for major, minor, patch in VERSION_HEADING.findall(content)]
    if not versions:
        errors.append("no release version headings found (EG-DOC-08)")
    elif versions != sorted(versions, reverse=True):
        errors.append("release sections are not newest first (EG-DOC-08)")
    return errors


def main() -> int:
    """Check CHANGELOG.md against the Keep a Changelog structure."""
    try:
        with open(CHANGELOG, encoding="utf-8") as changelog_file:
            content = changelog_file.read()
    except OSError as error:
        print(f"ERROR: cannot read {CHANGELOG}: {error}")
        return 2
    errors = changelog_errors(content)
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        return 1
    print("Changelog follows Keep a Changelog (EG-DOC-08).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
