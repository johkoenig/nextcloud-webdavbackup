# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Validate work-branch names against EG-GIT-12 and EG-GIT-13.

Usage: python3 tools/check_branch_name.py <branch-name>
"""

import re
import sys

TECHNICAL_PREFIXES = ("fix", "feat", "feature", "release", "maint", "dependabot", "chore", "vibe")
PREFIX_PATTERN = rf"(?:[a-z]{{1,4}}|{'|'.join(TECHNICAL_PREFIXES)})"
DESCRIPTION_PATTERN = r"[a-z0-9]+(?:-[a-z0-9]+)*"
NATIVE_DEPENDABOT_PATTERN = r"[a-z0-9]+(?:[-_./][a-z0-9]+)*"
BRANCH_NAME_PATTERN = re.compile(rf"^{PREFIX_PATTERN}/(?:[1-9][0-9]*-)?{DESCRIPTION_PATTERN}$")
NATIVE_BRANCH_NAME_PATTERN = re.compile(rf"^dependabot/{NATIVE_DEPENDABOT_PATTERN}$")


def is_valid_branch_name(name: str) -> bool:
    """Return whether a work-branch or native Dependabot name is valid."""
    return (
        BRANCH_NAME_PATTERN.fullmatch(name) is not None
        or NATIVE_BRANCH_NAME_PATTERN.fullmatch(name) is not None
    )


def main() -> int:
    """Validate the single branch name passed on the command line."""
    if len(sys.argv) != 2:
        print("Usage: check_branch_name.py <branch-name>")
        return 2
    if not is_valid_branch_name(sys.argv[1]):
        print(
            "Invalid branch name; expected an allowed prefix and lowercase kebab-case description, "
            "or a native lowercase Dependabot name (EG-GIT-12, EG-GIT-13)."
        )
        return 1
    print("Branch name check passed (EG-GIT-12, EG-GIT-13).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
