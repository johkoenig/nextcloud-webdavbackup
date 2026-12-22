# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Watch the upstream Engineering Guidelines releases against the local pin.

Compares the latest published stable release of johkoenig/engineering-guidelines
with .guidelines-version and opens an issue when a newer version exists, so a
pin bump becomes a normal pull request. Duplicate open issues are avoided and
the pin itself is never modified by this tool.

Requires the gh CLI with GH_TOKEN (provided by the guidelines-watch workflow).

Usage: python3 tools/guidelines_watch.py   (from the repository root)
"""

import re
import subprocess
import sys
from pathlib import Path

UPSTREAM = "johkoenig/engineering-guidelines"
PIN_FILE = Path(".guidelines-version")
VERSION_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")


def parse_version(tag: str) -> tuple[int, int, int] | None:
    """Parse a vX.Y.Z tag into a comparable tuple, or None if invalid."""
    match = VERSION_RE.match(tag.strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def is_newer(latest: str, pin: str) -> bool:
    """Return whether latest is a strictly newer stable version than pin."""
    latest_version = parse_version(latest)
    pin_version = parse_version(pin)
    if latest_version is None or pin_version is None:
        return False
    return latest_version > pin_version


def read_pin() -> str:
    """Read the pinned version from .guidelines-version."""
    return PIN_FILE.read_text(encoding="utf-8").strip()


def run_gh(args: list[str]) -> str:
    """Run a gh CLI command and return its stdout, raising on failure."""
    result = subprocess.run(["gh", *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def main() -> int:
    """Compare the upstream release with the pin and open an issue if behind."""
    pin = read_pin()
    try:
        latest = run_gh(["api", f"repos/{UPSTREAM}/releases/latest", "--jq", ".tag_name"])
    except RuntimeError as error:
        print(f"Unable to query the latest guidelines release: {error}")
        return 2
    print(f"pin={pin} latest={latest}")
    if not is_newer(latest, pin):
        print("Pin is current; no action needed.")
        return 0
    title = f"Update Engineering Guidelines pin to {latest}"
    try:
        existing = run_gh(["issue", "list", "--state", "open", "--search", f"{title} in:title", "--json", "number", "--jq", ".[0].number // empty"])
    except RuntimeError as error:
        print(f"Unable to search existing issues: {error}")
        return 2
    if existing:
        print(f"Issue #{existing} already tracks {latest}; no duplicate created.")
        return 0
    body = (
        f"The pin in `.guidelines-version` is `{pin}`, but the latest published stable Engineering Guidelines release is "
        f"[{latest}](https://github.com/{UPSTREAM}/releases/tag/{latest}).\n\n"
        "Bump the pin in `.guidelines-version` and all versioned references (AGENTS.md, CONTRIBUTING.md, pull request "
        "template) in a normal pull request; `tools/check_guidelines_pin.py` verifies consistency in CI.\n\n"
        "Review the rule changes between the pinned and the new release before bumping."
    )
    create_args = ["issue", "create", "--title", title, "--body", body, "--label", "documentation", "--label", "guidelines"]
    try:
        output = run_gh([*create_args, "--type", "Task"])
    except RuntimeError:
        output = run_gh(create_args)
        print("Note: native issue type could not be set automatically; a maintainer backfills it per EG-GIT-17.")
    print(f"Opened issue for the pin bump to {latest}: {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
