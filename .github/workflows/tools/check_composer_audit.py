# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Audit Composer dependencies for known vulnerabilities (EG-SEC-32).

Repository-owned companion to check_dependency_audit.py, which covers
pip-audit for Python requirements files. This script covers the PHP
ecosystem through the shared known_unfixed module:

- Strict composer audit JSON shape: `advisories` must be an object; each
  package's items must be a list; every advisory must be an object with a
  nonempty `advisoryId` or `cve` and a resolvable locked package version.
  Malformed structures raise ValueError and exit 2. A missing or
  unparseable `affectedVersions` remains FIX_UNKNOWN for evaluation, not a
  schema crash.
- Scanner exit codes other than 0 (clean) and 1 (findings) fail closed
  with exit 2 even when stdout is valid JSON. Scanner exit 1 with zero
  parsed findings is inconsistent and exits 2.
- Known-unfixed state is loaded and validated BEFORE the no-lock early
  return, so malformed state exits 2 and stale entries fail even when the
  lockfile disappears. Empty state may still skip without network.
- Issue verification distinguishes infrastructure/configuration/API
  failures (exit 2) from ordinary state failures (exit 1).

Usage:
    python3 .github/workflows/tools/check_composer_audit.py

Environment (only when known-unfixed entries exist):
    GITHUB_TOKEN       Token with "issues: read" permission.
    GITHUB_REPOSITORY  Repository in "owner/name" form.

Exit codes:
    0  audit clean or legitimately skipped with empty state
    1  findings, stale entries, or issue state failures
    2  scanner, JSON shape, state schema, or issue infrastructure failure
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import known_unfixed

REPO_ROOT = Path(__file__).resolve().parents[3]  # .github/workflows/tools/<file>.py -> repository root
COMPOSER_LOCK = "composer.lock"
ECOSYSTEM = "composer"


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
        list[dict[str, Any]]: One record per vulnerability with package,
            version, id, and fix_availability keys.

    Raises:
        ValueError: When the JSON shape is malformed: `advisories` is neither
            an empty list (clean audit) nor an object, a package's items are
            not a list, an advisory is not an object or lacks a nonempty
            `advisoryId`/`cve`, or the package has no resolvable locked
            version.
    """
    versions = locked_versions(lock)
    records: list[dict[str, Any]] = []
    advisories = audit.get("advisories")
    # Composer returns "advisories": [] (empty list) for a clean audit and
    # "advisories": {package: [...]} (object) when advisories exist.
    if isinstance(advisories, list):
        if advisories:
            raise ValueError("composer audit 'advisories' list must be empty when not an object")
        return records
    if not isinstance(advisories, dict):
        raise ValueError("composer audit output must contain an 'advisories' object or empty list")
    for package, items in advisories.items():
        if not isinstance(package, str) or not package.strip():
            raise ValueError("composer audit advisory key must be a nonempty package name")
        if not isinstance(items, list):
            raise ValueError(f"composer audit advisories for '{package}' must be a list")
        if package not in versions:
            raise ValueError(f"composer audit package '{package}' has no resolvable locked version")
        for adv_index, advisory in enumerate(items):
            if not isinstance(advisory, dict):
                raise ValueError(f"composer audit advisory {adv_index} of '{package}' must be an object")
            advisory_id = advisory.get("advisoryId") or advisory.get("cve")
            if not isinstance(advisory_id, str) or not advisory_id.strip():
                raise ValueError(
                    f"composer audit advisory {adv_index} of '{package}' lacks a nonempty 'advisoryId' or 'cve'"
                )
            constraint = advisory.get("affectedVersions")
            if isinstance(constraint, str):
                availability = known_unfixed.fix_availability_from_constraint(constraint)
            else:
                availability = known_unfixed.FixAvailability(known_unfixed.FIX_UNKNOWN, [])
            records.append(
                {
                    "package": package,
                    "version": versions[package],
                    "id": advisory_id,
                    "fix_availability": availability,
                }
            )
    return records


def audit_errors(
    vulnerabilities: list[dict[str, Any]],
    entries: list[known_unfixed.KnownUnfixedEntry],
) -> list[str]:
    """Return EG-SEC-32 errors for the found Composer vulnerabilities.

    Args:
        vulnerabilities (list[dict[str, Any]]): Records from
            collect_vulnerabilities, each with a fix_availability tri-state.
        entries (list[known_unfixed.KnownUnfixedEntry]): Validated
            known-unfixed entries from the shared module.

    Returns:
        list[str]: One error per unhandled vulnerability, per allowlisted
            vulnerability whose fix is available or unknown, and per stale
            composer entry.
    """
    errors = []
    finding_keys: set[tuple[str, str, str]] = set()
    for vuln in vulnerabilities:
        package = vuln["package"]
        version = vuln["version"]
        vuln_id = vuln["id"]
        availability = vuln["fix_availability"]
        finding_keys.add((vuln_id, package, version))
        entry = known_unfixed.find_match(entries, ECOSYSTEM, vuln_id, package, version)
        if entry is None:
            if availability.status == known_unfixed.FIX_AVAILABLE:
                fixes = ", ".join(availability.fix_versions)
            elif availability.status == known_unfixed.FIX_UNKNOWN:
                fixes = "unknown (unparseable or missing constraint)"
            else:
                fixes = "none"
            errors.append(
                f"unhandled vulnerability {vuln_id} in {package} {version} "
                f"(fix versions: {fixes}); bump the lock or add a known-unfixed entry "
                f"with ecosystem '{ECOSYSTEM}', a security-labeled issue, and the locked "
                f"version to {known_unfixed.ALLOWLIST_FILE} (EG-SEC-32)"
            )
        elif availability.status == known_unfixed.FIX_AVAILABLE:
            fixes = ", ".join(availability.fix_versions)
            errors.append(
                f"fix available ({fixes}) for allowlisted {vuln_id} in {package} {version}: "
                f"bump the lock, remove the {known_unfixed.ALLOWLIST_FILE} entry, and close "
                f"{entry.issue} (EG-SEC-32)"
            )
        elif availability.status == known_unfixed.FIX_UNKNOWN:
            errors.append(
                f"fix availability unknown for allowlisted {vuln_id} in {package} {version}: "
                f"the affectedVersions constraint is missing or unparseable and cannot prove "
                f"no fix exists; investigate, then bump the lock or confirm and document the "
                f"state in {known_unfixed.ALLOWLIST_FILE} (EG-SEC-32)"
            )
    stale = known_unfixed.find_stale(entries, ECOSYSTEM, finding_keys)
    errors.extend(known_unfixed.stale_errors(stale, ECOSYSTEM))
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
        int: 0 when the audit is clean or skipped with empty state, 1 on
            findings, stale entries, or issue state failures, 2 on scanner,
            JSON shape, state schema, or issue infrastructure failure.
    """
    # Load and validate known-unfixed state BEFORE any early return so
    # malformed state fails closed and stale entries are detected even when
    # the lockfile disappears.
    try:
        entries = known_unfixed.load_entries(REPO_ROOT)
    except ValueError as state_error:
        print(f"ERROR: cannot load known-unfixed state: {state_error}")
        return 2
    lock_path = REPO_ROOT / COMPOSER_LOCK
    if not lock_path.is_file():
        stale = known_unfixed.find_stale(entries, ECOSYSTEM, set())
        if stale:
            for error in known_unfixed.stale_errors(stale, ECOSYSTEM):
                print(f"ERROR: {error}")
            return 1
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
    # Fail closed on any scanner exit code other than 0 (clean) and 1
    # (findings reported), even when stdout happens to be valid JSON.
    if audit.returncode not in (0, 1):
        print(f"ERROR: composer audit scanner failed (exit {audit.returncode}): {audit.stderr.strip()[:200]}")
        return 2
    try:
        audit_data: Any = json.loads(audit.stdout)
    except json.JSONDecodeError:
        print(f"ERROR: composer audit did not produce valid JSON (exit {audit.returncode}): {audit.stderr.strip()[:200]}")
        return 2
    if not isinstance(audit_data, dict):
        print(f"ERROR: composer audit output must be a JSON object (exit {audit.returncode}) (EG-SEC-32)")
        return 2
    try:
        lock_data: Any = json.loads(lock_path.read_text(encoding="utf-8"))
        if not isinstance(lock_data, dict):
            print(f"ERROR: {COMPOSER_LOCK} must contain a JSON object (EG-SEC-32)")
            return 2
        findings = collect_vulnerabilities(audit_data, lock_data)
    except (json.JSONDecodeError, ValueError) as eval_error:
        print(f"ERROR: cannot evaluate audit output: {eval_error}")
        return 2
    # Scanner exit 1 means findings were reported; zero parsed findings is
    # inconsistent and fails closed instead of printing clean.
    if audit.returncode == 1 and not findings:
        print("ERROR: scanner reported findings (exit 1) but zero vulnerabilities parsed (EG-SEC-32)")
        return 2
    errors = audit_errors(findings, entries)
    verification = known_unfixed.verify_issues(entries)
    errors.extend(verification.state_errors)
    for error in errors:
        print(f"ERROR: {error}")
    if verification.infra_errors:
        for error in verification.infra_errors:
            print(f"ERROR: {error}")
        return 2
    if errors:
        return 1
    print(
        f"Composer audit clean: {len(findings)} vulnerabilities, "
        f"{len(entries)} known-unfixed entries (EG-SEC-32)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
