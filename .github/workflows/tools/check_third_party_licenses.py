# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Verify that THIRD-PARTY-LICENSES.md lists every declared dependency (EG-LAW-21).

Adapted from the EG template's check_third_party_licenses.py (MIT): the
requirements-file parsing and license-document matching are unchanged; this
repository adds composer.json parsing because the template script does not
cover PHP dependencies. Direct package names from composer.json `require`
and `require-dev` (excluding platform packages such as `php` and `ext-*`)
must also appear in THIRD-PARTY-LICENSES.md.

Every dependency declared in a git-tracked requirements file or composer.json
must appear in THIRD-PARTY-LICENSES.md with its license and provenance.
Package names are matched with word boundaries so that `mdformat` does not
match `mdformat-gfm`. When no manifest file exists (for example in a fresh
template project), the check skips.

Usage:
    python3 .github/workflows/tools/check_third_party_licenses.py
"""

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]  # .github/workflows/tools/<file>.py -> repository root
LICENSES_FILE = "THIRD-PARTY-LICENSES.md"
COMPOSER_MANIFEST = "composer.json"


def declared_dependencies(text: str) -> list[str]:
    """Return the package names declared in a requirements file's content.

    Args:
        text (str): Content of a requirements file.

    Returns:
        list[str]: Package names without version specifiers, extras, or comments.
    """
    names = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        name = re.split(r"[<>=!~\[]", stripped, maxsplit=1)[0].strip()
        if name:
            names.append(name)
    return names


def declared_dependencies_composer(text: str) -> list[str]:
    """Return the package names declared in a composer.json's content.

    Args:
        text (str): Content of a composer.json manifest.

    Returns:
        list[str]: Package names from `require` and `require-dev`, excluding
            platform packages (`php`, `ext-*`, `lib-*`).

    Raises:
        ValueError: When the manifest is not valid JSON or lacks object
            `require`/`require-dev` sections.
    """
    try:
        data: Any = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"composer.json is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("composer.json must contain a JSON object")
    names: list[str] = []
    for section in ("require", "require-dev"):
        deps = data.get(section)
        if deps is None:
            continue
        if not isinstance(deps, dict):
            raise ValueError(f"composer.json '{section}' must be an object")
        for name in deps:
            if not isinstance(name, str):
                raise ValueError(f"composer.json '{section}' keys must be strings")
            if name == "php" or name.startswith(("ext-", "lib-")):
                continue
            names.append(name)
    return names


def license_errors(dependencies: list[str], licenses_text: str) -> list[str]:
    """Return errors for dependencies missing from the licenses document.

    Args:
        dependencies (list[str]): Package names declared in the manifest files.
        licenses_text (str): Content of THIRD-PARTY-LICENSES.md.

    Returns:
        list[str]: One error per dependency not listed in the licenses document.
    """
    errors = []
    haystack = licenses_text.lower()
    for name in dependencies:
        pattern = re.compile(r"(?<![-\w])" + re.escape(name.lower()) + r"(?![-\w])")
        if not pattern.search(haystack):
            errors.append(f"dependency '{name}' is not listed in {LICENSES_FILE} (EG-LAW-21)")
    return errors


def main() -> int:
    """Check that every declared dependency is listed in THIRD-PARTY-LICENSES.md.

    Returns:
        int: 0 when all dependencies are listed or no manifest file exists,
            1 on missing entries, 2 on git or manifest parsing failure.
    """
    result = subprocess.run(
        ["git", "ls-files", "*requirements*.txt", COMPOSER_MANIFEST],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    if result.returncode != 0:
        print(f"ERROR: git failed: {result.stderr.strip()}")
        return 2
    files = result.stdout.split()
    if not files:
        print("SKIP: no requirements files or composer.json found (EG-LAW-21).")
        return 0
    licenses_path = REPO_ROOT / LICENSES_FILE
    if not licenses_path.is_file():
        print(f"ERROR: {LICENSES_FILE} is missing but manifest files exist (EG-LAW-21)")
        return 1
    licenses_text = licenses_path.read_text(encoding="utf-8")
    failures = 0
    for name in files:
        text = (REPO_ROOT / name).read_text(encoding="utf-8")
        try:
            if name == COMPOSER_MANIFEST:
                dependencies = declared_dependencies_composer(text)
            else:
                dependencies = declared_dependencies(text)
        except ValueError as parse_error:
            print(f"ERROR: cannot parse {name}: {parse_error} (EG-LAW-21)")
            return 2
        for error in license_errors(dependencies, licenses_text):
            print(f"ERROR: {error}")
            failures += 1
    if failures:
        return 1
    print(f"All declared dependencies are listed in {LICENSES_FILE} (EG-LAW-21).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
