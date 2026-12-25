# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Validate work-branch names against EG-DEV-21.

Branch names are lowercase and carry a prefix. Any prefix is allowed except a
small forbidden list that avoids duplicates: "feat" must be written "feature",
"bugfix" must be "fix". Branches opened by dependabot keep their native
generated names.
"""

import re
import sys

# Prefixes that would duplicate a written-out form and are therefore forbidden.
FORBIDDEN_PREFIXES = ("feat", "bugfix")
PREFIX_PATTERN = r"(?P<prefix>[a-z][a-z0-9-]*)"
DESCRIPTION_PATTERN = r"[a-z0-9]+(?:-[a-z0-9]+)*"
# Branches opened by dependabot keep their native generated names, which use
# underscores, dots, and slashes (for example dependabot/github_actions/actions/checkout-7.0.1).
NATIVE_PREFIXES = ("dependabot",)
NATIVE_DESCRIPTION_PATTERN = r"[a-z0-9]+(?:[-_./][a-z0-9]+)*"
BRANCH_NAME_PATTERN = re.compile(rf"^{PREFIX_PATTERN}/(?:[1-9][0-9]*-)?{DESCRIPTION_PATTERN}$")
NATIVE_BRANCH_NAME_PATTERN = re.compile(rf"^(?:{'|'.join(NATIVE_PREFIXES)})/{NATIVE_DESCRIPTION_PATTERN}$")


def is_valid_branch_name(name: str) -> bool:
    """Return whether a branch name follows the documented work-branch format.

    Branches opened by dependabot keep their native generated names.

    Args:
        name (str): Branch name to validate.

    Returns:
        bool: True when the prefix is allowed (not forbidden) and the description form matches.
    """
    match = BRANCH_NAME_PATTERN.fullmatch(name)
    if match is not None and match.group("prefix") not in FORBIDDEN_PREFIXES:
        return True
    return NATIVE_BRANCH_NAME_PATTERN.fullmatch(name) is not None


def main() -> int:
    """Validate the single branch name passed on the command line.

    Returns:
        int: 0 when the name is valid, 1 when it is invalid, 2 on usage error.
    """
    if len(sys.argv) != 2:
        print("Usage: check_branch_name.py <branch-name>")
        return 2
    if not is_valid_branch_name(sys.argv[1]):
        print("Invalid branch name; expected a lowercase prefix (except the forbidden list) and a kebab-case description.")
        return 1
    print("Branch name check passed (EG-DEV-21).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
