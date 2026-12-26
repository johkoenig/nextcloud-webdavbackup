# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Verify that THIRD-PARTY-LICENSES.md lists every declared dependency (EG-LAW-21).

Adapted from the EG template's check_third_party_licenses.py (MIT). This
repository makes three adaptations because the template script does not cover
this PHP/Nextcloud project:

1. composer.json parsing: direct package names from composer.json `require`
   and `require-dev` (excluding platform packages such as `php` and `ext-*`)
   are checked in addition to requirements-file dependencies.
2. Structured evidence: a dependency name anywhere in prose is insufficient.
   Each direct dependency needs a row in a Markdown table whose header
   names Package, License, and Provenance columns, with a nonempty license
   and an HTTP(S) provenance URL. Name-only, license-only, and
   provenance-only entries fail.
3. Direct-dependency scope (owner-selected interpretation boundary): only
   DIRECT manifest pins (requirements-ci.txt entries, composer.json
   require/require-dev) and DIRECT license entries are checked. Transitive
   dependencies are intentionally out of scope; no transitive Python
   lockfile is added and the license inventory is not expanded to
   transitive packages.

When no manifest file exists (for example in a fresh template project), the
check skips.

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
# A Markdown table separator row: | --- | --- | or |---|---| etc.
TABLE_SEPARATOR = re.compile(r"^\|(?:\s*:?-+:?\s*\|)+$")
# A Markdown link: [text](url)
MD_LINK = re.compile(r"^\[([^\]]+)\]\(([^)]+)\)$")
# An HTTP(S) URL anywhere in a cell (raw or inside a Markdown link).
HTTP_URL = re.compile(r"https?://[^\s|)]+")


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


def _split_table_row(line: str) -> list[str]:
    """Split a Markdown table row into its cell texts.

    Args:
        line (str): A Markdown table row starting and ending with `|`.

    Returns:
        list[str]: Stripped cell texts without the leading and trailing pipes.
    """
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _md_link_text(cell: str) -> str:
    """Extract the link text from a Markdown link cell, or return the cell.

    Args:
        cell (str): Table cell content, possibly a Markdown link `[text](url)`.

    Returns:
        str: The link text when the cell is exactly one Markdown link,
            otherwise the stripped cell content.
    """
    match = MD_LINK.match(cell.strip())
    if match:
        return match.group(1).strip()
    return cell.strip()


def _find_column(headers: list[str], candidates: tuple[str, ...]) -> int | None:
    """Find a column index by trying candidate header names.

    Args:
        headers (list[str]): Lowercase header cell texts.
        candidates (tuple[str, ...]): Acceptable header names in priority order.

    Returns:
        int | None: The column index, or None when no candidate matches.
    """
    for candidate in candidates:
        for index, header in enumerate(headers):
            if header == candidate:
                return index
    return None


def parse_license_entries(text: str) -> dict[str, tuple[str, str]]:
    """Parse structured license entries from Markdown tables in the document.

    Finds tables whose header row names Package (or Name/Dependency), License,
    and Provenance (or Source) columns. Returns a map of lowercase package
    name to (license_text, provenance_cell). Package names given as Markdown
    links contribute their link text.

    Args:
        text (str): Content of THIRD-PARTY-LICENSES.md.

    Returns:
        dict[str, tuple[str, str]]: Map of lowercase package name to a tuple
            of (license cell text, provenance cell text).
    """
    entries: dict[str, tuple[str, str]] = {}
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line.startswith("|") or i + 1 >= len(lines):
            i += 1
            continue
        separator = lines[i + 1].strip()
        if not TABLE_SEPARATOR.match(separator):
            i += 1
            continue
        headers = [_md_link_text(cell).lower() for cell in _split_table_row(line)]
        pkg_col = _find_column(headers, ("package", "name", "dependency"))
        lic_col = _find_column(headers, ("license",))
        prov_col = _find_column(headers, ("provenance", "source"))
        if pkg_col is None or lic_col is None or prov_col is None:
            i += 2
            continue
        j = i + 2
        while j < len(lines):
            row = lines[j].strip()
            if not row.startswith("|"):
                break
            cells = _split_table_row(row)
            needed = max(pkg_col, lic_col, prov_col)
            if len(cells) > needed:
                pkg_name = _md_link_text(cells[pkg_col])
                license_text = _md_link_text(cells[lic_col])
                provenance = cells[prov_col]
                if pkg_name:
                    entries[pkg_name.lower()] = (license_text, provenance)
            j += 1
        i = j
    return entries


def license_errors(dependencies: list[str], licenses_text: str) -> list[str]:
    """Return errors for dependencies lacking structured license evidence.

    Each dependency needs a row in a Markdown table with Package, License,
    and Provenance columns, carrying a nonempty license and an HTTP(S)
    provenance URL. A name mentioned only in prose, a row without a license,
    or a row without an HTTP(S) provenance URL all fail.

    Args:
        dependencies (list[str]): Package names declared in the manifest files.
        licenses_text (str): Content of THIRD-PARTY-LICENSES.md.

    Returns:
        list[str]: One error per dependency missing structured evidence.
    """
    entries = parse_license_entries(licenses_text)
    errors = []
    for name in dependencies:
        key = name.lower()
        if key not in entries:
            errors.append(
                f"dependency '{name}' has no structured Package/License/Provenance table entry "
                f"in {LICENSES_FILE} (EG-LAW-21)"
            )
            continue
        license_text, provenance = entries[key]
        if not license_text:
            errors.append(f"dependency '{name}' has an empty license in {LICENSES_FILE} (EG-LAW-21)")
        if not HTTP_URL.search(provenance):
            errors.append(f"dependency '{name}' has no HTTP(S) provenance URL in {LICENSES_FILE} (EG-LAW-21)")
    return errors


def main() -> int:
    """Check that every declared dependency has structured license evidence.

    Returns:
        int: 0 when all dependencies are listed with license and provenance
            or no manifest file exists, 1 on missing evidence, 2 on git or
            manifest parsing failure.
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
    print(f"All declared dependencies have structured license evidence in {LICENSES_FILE} (EG-LAW-21).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
