# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Validate that a pull request body references its issue (EG-GIT-16).

The CI workflow passes the pull request body and actor login in the PR_BODY
and PR_ACTOR environment variables. Dependabot pull requests are exempt because
their generated bodies link dependencies rather than project issues. Trivial
fixes that cannot reasonably be discussed first are exempt per EG-GIT-16; they
must state the reason in the pull request, which a mechanical check cannot
judge, so the maintainer resolves such exceptions explicitly.

Usage: PR_BODY="..." PR_ACTOR="..." python3 tools/check_pr_reference.py
"""

import os
import re
import sys

REFERENCE_PATTERN = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?|refs?|references?|part of)\s+#\d+", re.IGNORECASE)
EXEMPT_ACTORS = frozenset({"dependabot[bot]"})


def has_issue_reference(body: str) -> bool:
    """Return whether the pull request body references an issue number."""
    return REFERENCE_PATTERN.search(body) is not None


def is_exempt_actor(login: str) -> bool:
    """Return whether the pull request actor is exempt from issue references."""
    return login in EXEMPT_ACTORS


def main() -> int:
    """Validate the pull request body and actor from the environment."""
    body = os.environ.get("PR_BODY")
    actor = os.environ.get("PR_ACTOR", "")
    if body is None:
        print("PR_BODY is required")
        return 2
    if is_exempt_actor(actor):
        print("Pull request issue reference check passed (EG-GIT-16; Dependabot exemption).")
        return 0
    if not has_issue_reference(body):
        print("Pull request body must reference its issue, for example 'Closes #42' or 'Refs #42' (EG-GIT-16).")
        return 1
    print("Pull request issue reference check passed (EG-GIT-16).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
