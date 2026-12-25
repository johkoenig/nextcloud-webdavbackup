# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Watch the upstream Engineering Guidelines releases against the local pin.

Compares the latest published stable release of johkoenig/engineering-guidelines
with the `guidelines_version` pin in .eg.yaml (ADR-0003) and opens an issue when
a newer version exists, so a pin bump becomes a normal pull request. Duplicate
open issues are avoided and the pin itself is never modified by this tool.

Requires the gh CLI with GH_TOKEN (provided by the guidelines-watch workflow).

Usage:
    python3 .github/workflows/tools/guidelines_watch.py   (from the repository root)
"""

import re
import subprocess
import sys
from pathlib import Path

UPSTREAM = "johkoenig/engineering-guidelines"
CONFIG_FILE = Path(".eg.yaml")
PIN_PATTERN = re.compile(r"^guidelines_version:\s*(\S+)\s*$", re.MULTILINE)
VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


def parse_version(tag: str) -> tuple[int, int, int] | None:
    """Parse a version string (with or without leading v) into a comparable tuple.

    Args:
        tag (str): Version string such as "v2.0.0" or "2.0.0".

    Returns:
        tuple[int, int, int] | None: Comparable version tuple, or None if invalid.
    """
    match = VERSION_RE.match(tag.strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def is_newer(latest: str, pin: str) -> bool:
    """Return whether latest is a strictly newer stable version than pin.

    Args:
        latest (str): Latest published upstream version tag.
        pin (str): Locally pinned guidelines version.

    Returns:
        bool: True when latest parses as a version strictly greater than
            pin; False when either version is invalid or not newer.
    """
    latest_version = parse_version(latest)
    pin_version = parse_version(pin)
    if latest_version is None or pin_version is None:
        return False
    return latest_version > pin_version


def read_pin() -> str:
    """Read the pinned version from .eg.yaml (guidelines_version, ADR-0003).

    Returns:
        str: The pinned version, normalized without a leading v.

    Raises:
        RuntimeError: When .eg.yaml is missing or has no guidelines_version.
    """
    text = CONFIG_FILE.read_text(encoding="utf-8")
    match = PIN_PATTERN.search(text)
    if match is None:
        raise RuntimeError(f"{CONFIG_FILE} has no guidelines_version pin")
    return match.group(1).strip()


def run_gh(args: list[str]) -> str:
    """Run a gh CLI command and return its stdout, raising on failure.

    Args:
        args (list[str]): gh CLI arguments following the `gh` executable.

    Returns:
        str: The command's standard output, stripped of surrounding
            whitespace.

    Raises:
        RuntimeError: When the gh command exits with a non-zero status.
    """
    result = subprocess.run(["gh", *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def main() -> int:
    """Compare the upstream release with the pin and open an issue if behind.

    Returns:
        int: 0 when the pin is current or an issue was opened or already
            exists, 2 when the pin or the upstream release cannot be read.
    """
    try:
        pin = read_pin()
    except (OSError, RuntimeError) as error:
        print(f"Unable to read the guidelines pin from {CONFIG_FILE}: {error}")
        return 2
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
        f"The `guidelines_version` pin in `.eg.yaml` is `{pin}`, but the latest published stable Engineering Guidelines release is "
        f"[{latest}](https://github.com/{UPSTREAM}/releases/tag/{latest}).\n\n"
        "Bump the pin in `.eg.yaml` and all versioned references (AGENTS.md, CONTRIBUTING.md, pull request "
        "template) in a normal pull request; `.github/workflows/tools/check_eg_config.py` validates the config in CI.\n\n"
        "Review the rule changes between the pinned and the new release before bumping: consumers re-check rules "
        "whose `last-change` marker is semver-newer than the pin (ADR-0002)."
    )
    create_args = ["issue", "create", "--title", title, "--body", body, "--label", "documentation", "--label", "guidelines"]
    try:
        output = run_gh([*create_args, "--type", "Task"])
    except RuntimeError:
        output = run_gh(create_args)
        print("Note: native issue type could not be set automatically; a maintainer backfills it per EG-DEV-31.")
    print(f"Opened issue for the pin bump to {latest}: {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
