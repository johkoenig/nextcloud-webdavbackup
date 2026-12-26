# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Audit Composer dependencies for known vulnerabilities (EG-SEC-32).

Repository-owned companion to check_dependency_audit.py, which covers
pip-audit for Python requirements files. This script covers the PHP
ecosystem: it runs `composer audit --format=json --locked` and evaluates
the findings against the known-unfixed list at the repository root
(known-unfixed.json) through the shared known_unfixed module:

- Schema validation: every entry needs ecosystem, id, package, version,
  issue, and reason; malformed entries fail closed.
- Matching by ecosystem + id + package + version, so one ecosystem or
  version cannot authorize another.
- Stale-entry detection for the composer ecosystem.
- GitHub issue state and security-label verification when entries exist.
- Fail-closed fix-availability tri-state: only a strict `<X` upper bound
  in the advisory's affectedVersions constraint identifies X as a fix.
  Inclusive upper bounds (`<=X`), wildcards, exact-version constraints,
  and unrecognized syntax yield UNKNOWN, which fails closed for
  allowlisted entries.

Scanner exit codes other than 0 (clean) and 1 (findings) fail closed with
exit 2 even when stdout is valid JSON. When no composer.lock exists, the
check skips.

Usage:
    python3 .github/workflows/tools/check_composer_audit.py

Environment (only when known-unfixed entries exist):
    GITHUB_TOKEN       Token with "issues: read" permission.
    GITHUB_REPOSITORY  Repository in "owner/name" form.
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
            constraint = advisory.get("affectedVersions")
            if isinstance(constraint, str):
                availability = known_unfixed.fix_availability_from_constraint(constraint)
            else:
                availability = known_unfixed.FixAvailability(known_unfixed.FIX_UNKNOWN, [])
            pkg = package if isinstance(package, str) else "?"
            records.append(
                {
                    "package": pkg,
                    "version": versions.get(pkg, "?"),
                    "id": advisory_id if isinstance(advisory_id, str) else "?",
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
        int: 0 when the audit is clean or skipped, 1 on findings, 2 on
            scanner, state, or issue-verification failure.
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
    if not isinstance(audit_data, dict) or "advisories" not in audit_data:
        print(f"ERROR: composer audit output lacks 'advisories' (exit {audit.returncode}) (EG-SEC-32)")
        return 2
    try:
        lock_data: Any = json.loads(lock_path.read_text(encoding="utf-8"))
        if not isinstance(lock_data, dict):
            print(f"ERROR: {COMPOSER_LOCK} must contain a JSON object (EG-SEC-32)")
            return 2
        findings = collect_vulnerabilities(audit_data, lock_data)
        entries = known_unfixed.load_entries(REPO_ROOT)
    except (json.JSONDecodeError, ValueError) as eval_error:
        print(f"ERROR: cannot evaluate audit output or known-unfixed state: {eval_error}")
        return 2
    errors = audit_errors(findings, entries)
    errors.extend(known_unfixed.verify_issues(entries))
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        return 1
    print(
        f"Composer audit clean: {len(findings)} vulnerabilities, "
        f"{len(entries)} known-unfixed entries (EG-SEC-32)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
