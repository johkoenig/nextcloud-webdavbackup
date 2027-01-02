#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Suppress unsafe Playwright artifacts before they are published.

The command prints counts and reasons only. It never copies artifact content
into diagnostics. Failure reports, screenshots, and traces are suppressed because
they can contain one-time secrets or request data.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path


SENSITIVE_MARKERS = (
    b"e2e-old-password",
    b"e2e-new-password",
    b"e2e-test-password",
    b"testuser1-pass",
    b"admin / admin",
    b"authorization: basic",
    b"set-cookie:",
    b"passwordhash",
)
SENSITIVE_PATTERNS = (
    re.compile(rb'"(?:password|passwd|token|secret|hash)"\s*:', re.IGNORECASE),
    re.compile(rb"(?:password|passwd|token|secret|hash)\s*[:=]", re.IGNORECASE),
)


def contains_sensitive_material(data: bytes) -> bool:
    lowered = data.lower()
    if any(marker in lowered for marker in SENSITIVE_MARKERS):
        return True
    return any(pattern.search(data) for pattern in SENSITIVE_PATTERNS)


def remove_file(path: Path) -> None:
    if path.is_file() or path.is_symlink():
        path.unlink()


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[2] not in {"success", "failure"}:
        print("Usage: sanitize_artifacts.py APP_ROOT success|failure", file=sys.stderr)
        return 2
    root = Path(sys.argv[1]).resolve()
    outcome = sys.argv[2]
    report = root / "playwright-report"
    results = root / "test-results"
    diagnostics = results / "sanitized-diagnostics.txt"
    suppressed = 0

    if outcome == "failure" and report.exists():
        for path in sorted(report.rglob("*"), reverse=True):
            if path.is_dir() and not path.is_symlink():
                path.rmdir()
            else:
                remove_file(path)
        suppressed += 1

    for directory in (report, results):
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*"), reverse=True):
            if path == diagnostics or path.is_dir():
                continue
            if path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                remove_file(path)
                suppressed += 1
                continue
            if path.suffix.lower() == ".zip":
                remove_file(path)
                suppressed += 1
                continue
            if outcome == "failure":
                remove_file(path)
                suppressed += 1
                continue
            try:
                data = path.read_bytes()
            except OSError:
                remove_file(path)
                suppressed += 1
                continue
            if contains_sensitive_material(data):
                remove_file(path)
                suppressed += 1

    results.mkdir(parents=True, exist_ok=True)
    with diagnostics.open("a", encoding="utf-8") as stream:
        stream.write(f"playwright_artifacts_outcome={outcome}\n")
        stream.write(f"playwright_artifacts_suppressed={suppressed}\n")
        stream.write("unsafe screenshots, traces, and failure reports were not published\n")
    print(f"Sanitized Playwright artifacts: {suppressed} item(s) suppressed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
