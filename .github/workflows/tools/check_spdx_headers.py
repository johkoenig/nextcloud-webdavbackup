# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Verify SPDX headers in comment-capable files (EG-LAW-11).

Adapted from the EG template's check_spdx_headers.py (MIT): the file
classification is extended for this PHP/Nextcloud repository (PHP, XML,
shell, JS, SVG and extensionless config files are comment-capable here too),
and tracked files that match neither the checked nor the exempt sets are
reported as unclassified instead of being silently ignored. The header
validation itself is unchanged: license header first, copyright header
second, contiguous or separated by one blank line.

Every file whose format supports comments carries two SPDX headers naming
the license and the copyright holder. Formats without comment syntax
(JSON manifests, lockfiles) and the verbatim LICENSE text are exempt.

Usage:
    python3 .github/workflows/tools/check_spdx_headers.py
"""

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]  # .github/workflows/tools/<file>.py -> repository root
# Comment-capable suffixes in this repository (template set extended for PHP).
SUFFIXES = {
    ".md", ".yaml", ".yml", ".toml", ".xml", ".php", ".py",
    ".sh", ".bash", ".js", ".mjs", ".ts", ".vue", ".css", ".scss", ".svg", ".txt",
}
# Comment-capable tracked files without a suffix or with a special name.
EXTRA_FILES = {".gitignore", ".editorconfig", ".github/CODEOWNERS", ".githooks/pre-commit"}
# Formats without comment syntax and the verbatim license text.
EXEMPT_SUFFIXES = {".json", ".lock"}
EXEMPT_FILES = {"LICENSE"}
LICENSE_TAG = "SPDX-License-Identifier:"
COPYRIGHT_TAG = "SPDX-FileCopyrightText:"


def commentable_files(root: Path) -> tuple[list[str], list[str]]:
    """Return (files to check, unclassified files) among git-tracked files.

    Args:
        root (Path): Repository root directory in which to run `git ls-files`.

    Returns:
        tuple[list[str], list[str]]: Repository-relative POSIX paths to check
            and tracked paths that match neither the checked nor the exempt set.

    Raises:
        RuntimeError: When `git ls-files` fails.
    """
    result = subprocess.run(["git", "ls-files"], capture_output=True, text=True, cwd=root)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git ls-files failed")
    checked: list[str] = []
    unclassified: list[str] = []
    for name in result.stdout.split():
        path = Path(name)
        if name in EXEMPT_FILES or path.suffix in EXEMPT_SUFFIXES:
            continue
        if path.suffix in SUFFIXES or name in EXTRA_FILES:
            checked.append(name)
        else:
            unclassified.append(name)
    return checked, unclassified


def header_errors(text: str) -> list[str]:
    """Return the SPDX header violations of one file's content.

    Args:
        text (str): File content to check for SPDX license and copyright headers.

    Returns:
        list[str]: One error per violation (missing, misordered, or wrongly separated headers).
    """
    lines = text.splitlines()
    license_at = [i for i, line in enumerate(lines) if LICENSE_TAG in line]
    copyright_at = [i for i, line in enumerate(lines) if COPYRIGHT_TAG in line]
    errors = []
    if not license_at:
        errors.append(f"missing {LICENSE_TAG} header")
    if not copyright_at:
        errors.append(f"missing {COPYRIGHT_TAG} header")
    if license_at and copyright_at:
        license_idx, copyright_idx = license_at[0], copyright_at[0]
        if copyright_idx < license_idx:
            errors.append("copyright header appears before the license header")
        elif copyright_idx > license_idx + 2:
            errors.append("license and copyright headers must be contiguous or separated by one blank line")
        elif copyright_idx == license_idx + 2 and lines[license_idx + 1].strip():
            errors.append("only a blank line may separate the two SPDX headers")
    return errors


def main() -> int:
    """Check every comment-capable file for valid SPDX headers.

    Returns:
        int: 0 when all headers are valid, 1 on findings, 2 on git failure.
    """
    try:
        files, unclassified = commentable_files(REPO_ROOT)
    except RuntimeError as git_error:
        print(f"ERROR: git failed: {git_error}")
        return 2
    failures = 0
    for name in unclassified:
        print(f"ERROR: {name}: unclassified file, add it to the checked or exempt set (EG-LAW-11)")
        failures += 1
    for name in files:
        for error in header_errors((REPO_ROOT / name).read_text(encoding="utf-8")):
            print(f"ERROR: {name}: {error}")
            failures += 1
    if failures:
        return 1
    print(f"SPDX headers valid in {len(files)} files (license first, EG-LAW-11).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
