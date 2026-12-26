# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Audit Composer dependencies for known vulnerabilities (EG-SEC-32).

Repository-owned companion to the EG template's check_dependency_audit.py
(MIT), which covers pip-audit for Python requirements files. This script
covers the PHP ecosystem: it runs `composer audit --format=json --locked`
and evaluates the findings against the known-unfixed list at the repository
root (known-unfixed.json), using the same state model as the EG pip gate:

- A vulnerability with an available fix must be fixed by bumping the lock.
- A vulnerability without an available fix may be carried on the
  known-unfixed list, whose entries reference their security-labeled issue.
- An allowlisted vulnerability that now has a fix available is reported:
  the lock must be bumped, the list entry removed, and the issue closed.

Fix availability is derived from the advisory's affectedVersions constraint:
a strict `<X.Y.Z` upper bound names the first fixed version; a constraint
without an upper bound means no fix is known. The gate re-evaluates fix
availability on every run. Scanner or infrastructure failures fail closed
(exit 2). When no composer.lock exists, the check skips.

Usage:
    python3 .github/workflows/tools/check_composer_audit.py
"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]  # .github/workflows/tools/<file>.py -> repository root
ALLOWLIST_FILE = "known-unfixed.json"
COMPOSER_LOCK = "composer.lock"
FIX_VERSION_PATTERN = re.compile(r"^<\s*([0-9][0-9A-Za-z.\-]*)$")


def load_allowlist(root: Path) -> list[dict[str, Any]]:
    """Return the known-unfixed entries; a missing file means an empty list.

    Args:
        root (Path): Repository root containing known-unfixed.json.

    Returns:
        list[dict[str, Any]]: Allowlist entries from the 'entries' list of the file.

    Raises:
        ValueError: When the file exists but does not contain an 'entries' list.
    """
    path = root / ALLOWLIST_FILE
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise ValueError(f"{ALLOWLIST_FILE} must contain an 'entries' list")
    return [entry for entry in entries if isinstance(entry, dict)]


def fix_versions_from_constraint(constraint: str) -> list[str]:
    """Extract potential fix versions from a composer affectedVersions constraint.

    Args:
        constraint (str): Composer semver constraint, for example ">=1.0,<1.2.3".

    Returns:
        list[str]: Upper bounds of strict `<` comparators, which name the first
            fixed versions. Empty when the constraint has no upper bound.
    """
    fixes = []
    for part in constraint.split("|"):
        for comparator in part.split(","):
            match = FIX_VERSION_PATTERN.match(comparator.strip())
            if match:
                fixes.append(match.group(1))
    return fixes


def locked_versions(lock: dict[str, Any]) -> dict[str, str]:
    """Build a package-name-to-version map from a composer.lock document.

    Args:
        lock (dict[str, Any]): Parsed composer.lock JSON document.

    Returns:
        dict[str, str]: Map of package name to locked version string.
    """
    versions: dict[str, str] = {}
    for section in ("packages", "packages-dev"):
        entries = lock.get(section)
        if not isinstance(entries, list):
            continue
        for package in entries:
            if not isinstance(package, dict):
                continue
            name = package.get("name")
            version = package.get("version")
            if isinstance(name, str) and isinstance(version, str):
                versions[name] = version
    return versions


def collect_vulnerabilities(audit: dict[str, Any], lock: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten composer audit JSON output into vulnerability records.

    Args:
        audit (dict[str, Any]): Parsed composer audit JSON document.
        lock (dict[str, Any]): Parsed composer.lock JSON document.

    Returns:
        list[dict[str, Any]]: One record per vulnerability with package, version,
            id, and fix_versions keys.
    """
    versions = locked_versions(lock)
    records: list[dict[str, Any]] = []
    advisories = audit.get("advisories")
    if not isinstance(advisories, dict):
        return records
    for package, items in advisories.items():
        if not isinstance(items, list):
            continue
        for advisory in items:
            if not isinstance(advisory, dict):
                continue
            advisory_id = advisory.get("advisoryId") or advisory.get("cve") or "?"
            constraint = advisory.get("affectedVersions", "")
            fix_versions = fix_versions_from_constraint(constraint) if isinstance(constraint, str) else []
            records.append(
                {
                    "package": package if isinstance(package, str) else "?",
                    "version": versions.get(package, "?") if isinstance(package, str) else "?",
                    "id": advisory_id if isinstance(advisory_id, str) else "?",
                    "fix_versions": fix_versions,
                }
            )
    return records


def audit_errors(vulnerabilities: list[dict[str, Any]], allowlist: list[dict[str, Any]]) -> list[str]:
    """Return EG-SEC-32 errors for the found vulnerabilities.

    Args:
        vulnerabilities (list[dict[str, Any]]): Vulnerability records from collect_vulnerabilities.
        allowlist (list[dict[str, Any]]): Known-unfixed entries from load_allowlist.

    Returns:
        list[str]: One error per unhandled vulnerability or allowlisted vulnerability with a fix available.
    """
    errors = []
    for vuln in vulnerabilities:
        entry = next(
            (
                item
                for item in allowlist
                if item.get("id") == vuln["id"] and item.get("package", vuln["package"]) == vuln["package"]
            ),
            None,
        )
        if entry is None:
            fixes = ", ".join(vuln["fix_versions"]) or "none"
            errors.append(
                f"unhandled vulnerability {vuln['id']} in {vuln['package']} {vuln['version']} "
                f"(fix versions: {fixes}); bump the lock or add a known-unfixed entry "
                f"with a security-labeled issue to {ALLOWLIST_FILE} (EG-SEC-32)"
            )
        elif vuln["fix_versions"]:
            errors.append(
                f"fix available for allowlisted {vuln['id']} in {vuln['package']}: "
                f"bump the lock, remove the {ALLOWLIST_FILE} entry, and close {entry.get('issue', 'the issue')} (EG-SEC-32)"
            )
    return errors


def find_composer_command() -> list[str]:
    """Return the composer invocation command for this environment.

    Returns:
        list[str]: Command prefix to invoke composer. Prefers `composer` on
            PATH; falls back to `php` with a composer.phar in the repository
            root or the system temporary directory.
    """
    try:
        probe = subprocess.run(["composer", "--version"], capture_output=True, text=True, cwd=REPO_ROOT)
    except OSError:
        probe = None
    if probe is not None and probe.returncode == 0:
        return ["composer"]
    for candidate in (REPO_ROOT / "composer.phar", Path(tempfile.gettempdir()) / "composer.phar"):
        if candidate.is_file():
            return ["php", str(candidate)]
    return ["composer"]


def main() -> int:
    """Run the composer audit and evaluate findings against the allowlist.

    Returns:
        int: 0 when the audit is clean or skipped, 1 on findings, 2 on scanner
            or evaluation failure.
    """
    lock_path = REPO_ROOT / COMPOSER_LOCK
    if not lock_path.is_file():
        print(f"SKIP: no {COMPOSER_LOCK} found (EG-SEC-32).")
        return 0
    command = find_composer_command()
    try:
        audit = subprocess.run(
            [*command, "audit", "--format=json", "--locked", "--no-interaction"],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
            timeout=300,
        )
    except (OSError, subprocess.TimeoutExpired) as scan_error:
        print(f"ERROR: composer audit scanner failed: {type(scan_error).__name__} (EG-SEC-32)")
        return 2
    try:
        audit_data: Any = json.loads(audit.stdout)
    except json.JSONDecodeError:
        print(f"ERROR: composer audit did not produce valid JSON (exit {audit.returncode}): {audit.stderr.strip()[:200]}")
        return 2
    if not isinstance(audit_data, dict) or "advisories" not in audit_data:
        print(f"ERROR: composer audit output lacks 'advisories' (exit {audit.returncode}) (EG-SEC-32)")
        return 2
    try:
        lock_data: Any = json.loads(lock_path.read_text(encoding="utf-8"))
        if not isinstance(lock_data, dict):
            print(f"ERROR: {COMPOSER_LOCK} must contain a JSON object (EG-SEC-32)")
            return 2
        findings = collect_vulnerabilities(audit_data, lock_data)
        allowlist = load_allowlist(REPO_ROOT)
    except (json.JSONDecodeError, ValueError) as eval_error:
        print(f"ERROR: cannot evaluate audit output: {eval_error}")
        return 2
    errors = audit_errors(findings, allowlist)
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        return 1
    print(f"Composer audit clean: {len(findings)} vulnerabilities, {len(allowlist)} allowlisted (EG-SEC-32).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
