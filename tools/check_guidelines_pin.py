# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Enforce the single-source invariant for the Engineering Guidelines pin.

.guidelines-version is the only place where the pinned version number is
written. AGENTS.md, CONTRIBUTING.md, and .github/PULL_REQUEST_TEMPLATE.md
must reference that file instead of restating the version or linking a
versioned tag, so a future bump touches exactly one file.
CHANGELOG.md is intentionally exempt: historical entries keep the version
that was current when they were written.

Usage: python3 tools/check_guidelines_pin.py   (from the repository root)
"""

import re
import sys
from pathlib import Path

PIN_FILE = Path(".guidelines-version")
VERSION_PATTERN = r"v\d+\.\d+\.\d+"
PIN_REFERENCE = ".guidelines-version"
REFERENCES = (
    ("AGENTS.md", Path("AGENTS.md")),
    ("CONTRIBUTING.md", Path("CONTRIBUTING.md")),
    (".github/PULL_REQUEST_TEMPLATE.md", Path(".github/PULL_REQUEST_TEMPLATE.md")),
)
# Contexts in which a hardcoded version would duplicate the pin file.
HARDCODED_PATTERNS = (
    re.compile(r"Pinned guidelines version:\s*v", re.IGNORECASE),
    re.compile(r"pinned at\s+v", re.IGNORECASE),
    re.compile(r"engineering-guidelines/blob/v", re.IGNORECASE),
)


def evaluate_pin(pin: str, texts: dict[str, str]) -> list[str]:
    """Return invariant violations between the pin and the reference texts."""
    if not re.fullmatch(VERSION_PATTERN, pin):
        return [f".guidelines-version: invalid version format: {pin!r}"]
    errors = []
    for name, _path in REFERENCES:
        text = texts.get(name, "")
        if PIN_REFERENCE not in text:
            errors.append(f"{name}: does not reference {PIN_REFERENCE}; the pin must be discoverable from here")
        for pattern in HARDCODED_PATTERNS:
            if pattern.search(text):
                errors.append(f"{name}: hardcodes a guidelines version; reference {PIN_REFERENCE} instead")
    return errors


def main() -> int:
    """Check the pin file against all reference files."""
    try:
        pin = PIN_FILE.read_text(encoding="utf-8").strip()
    except OSError as error:
        print(f"Unable to read {PIN_FILE}: {type(error).__name__}")
        return 2
    texts = {}
    for name, path in REFERENCES:
        try:
            texts[name] = path.read_text(encoding="utf-8")
        except OSError as error:
            print(f"Unable to read {path}: {type(error).__name__}")
            return 2
    errors = evaluate_pin(pin, texts)
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        print(f"{len(errors)} guidelines pin invariant violation(s) found.")
        return 1
    print(f"Guidelines pin single-source check passed ({pin}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
