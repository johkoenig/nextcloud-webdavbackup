# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Audit declared Python dependencies for known vulnerabilities (EG-SEC-32).

Adapted from the EG template's check_dependency_audit.py (MIT). The pip-audit
scanner invocation is retained; JSON shape validation, known-unfixed state
handling, and exit semantics are hardened through the shared known_unfixed
module and strict structural checks:

- Strict pip-audit JSON shape: the top level must be an object with a
  `dependencies` list; every dependency must be an object with nonempty
  string `name` and `version` and a `vulns` list; every vulnerability must
  be an object with a nonempty string `id`. Malformed structures raise
  ValueError and exit 2; they never silently flatten to zero findings.
- Scanner exit 1 (findings reported) with zero parsed findings is
  inconsistent and exits 2. Exit 0 with findings evaluates them normally.
- Known-unfixed state is loaded and validated BEFORE the no-requirements
  early return, so malformed state exits 2 and stale entries fail even when
  the manifest disappears. Empty state may still skip without network.
- Issue verification distinguishes infrastructure/configuration/API
  failures (exit 2) from ordinary state failures such as a closed issue or
  a missing security label (exit 1).

Usage:
    python3 .github/workflows/tools/check_dependency_audit.py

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
from pathlib import Path
from typing import Any

import known_unfixed

REPO_ROOT = Path(__file__).resolve().parents[3]  # .github/workflows/tools/<file>.py -> repository root
ECOSYSTEM = "pip"


def collect_vulnerabilities(audit: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten pip-audit JSON output into vulnerability records.

    Args:
        audit (dict[str, Any]): Parsed pip-audit JSON document.

    Returns:
        list[dict[str, Any]]: One record per vulnerability with package,
            version, id, and fix_availability keys.

    Raises:
        ValueError: When the JSON shape is malformed: missing or non-list
            `dependencies`, a dependency that is not an object or lacks
            nonempty string `name`/`version` or a `vulns` list, or a
            vulnerability that is not an object or lacks a nonempty string
            `id`.
    """
    dependencies = audit.get("dependencies")
    if not isinstance(dependencies, list):
        raise ValueError("pip-audit output must contain a 'dependencies' list")
    records: list[dict[str, Any]] = []
    for dep_index, dependency in enumerate(dependencies):
        if not isinstance(dependency, dict):
            raise ValueError(f"pip-audit dependency {dep_index} must be an object")
        name = dependency.get("name")
        version = dependency.get("version")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"pip-audit dependency {dep_index} lacks a nonempty string 'name'")
        if not isinstance(version, str) or not version.strip():
            raise ValueError(f"pip-audit dependency {dep_index} ({name}) lacks a nonempty string 'version'")
        vulns = dependency.get("vulns")
        if not isinstance(vulns, list):
            raise ValueError(f"pip-audit dependency {dep_index} ({name}) lacks a 'vulns' list")
        for vuln_index, vuln in enumerate(vulns):
            if not isinstance(vuln, dict):
                raise ValueError(f"pip-audit vulnerability {vuln_index} of {name} must be an object")
            vuln_id = vuln.get("id")
            if not isinstance(vuln_id, str) or not vuln_id.strip():
                raise ValueError(f"pip-audit vulnerability {vuln_index} of {name} lacks a nonempty string 'id'")
            fix_availability = known_unfixed.fix_availability_from_pip(vuln.get("fix_versions"))
            records.append(
                {
                    "package": name,
                    "version": version,
                    "id": vuln_id,
                    "fix_availability": fix_availability,
                }
            )
    return records


def audit_errors(
    vulnerabilities: list[dict[str, Any]],
    entries: list[known_unfixed.KnownUnfixedEntry],
) -> list[str]:
    """Return EG-SEC-32 errors for the found pip vulnerabilities.

    Args:
        vulnerabilities (list[dict[str, Any]]): Records from
            collect_vulnerabilities, each with a fix_availability tri-state.
        entries (list[known_unfixed.KnownUnfixedEntry]): Validated
            known-unfixed entries from the shared module.

    Returns:
        list[str]: One error per unhandled vulnerability, per allowlisted
            vulnerability whose fix is available or unknown, and per stale
            pip entry.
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
                fixes = "unknown (unparseable or missing fix data)"
            else:
                fixes = "none"
            errors.append(
                f"unhandled vulnerability {vuln_id} in {package} {version} "
                f"(fix versions: {fixes}); bump the pin or add a known-unfixed entry "
                f"with ecosystem '{ECOSYSTEM}', a security-labeled issue, and the audited "
                f"version to {known_unfixed.ALLOWLIST_FILE} (EG-SEC-32)"
            )
        elif availability.status == known_unfixed.FIX_AVAILABLE:
            fixes = ", ".join(availability.fix_versions)
            errors.append(
                f"fix available ({fixes}) for allowlisted {vuln_id} in {package} {version}: "
                f"bump the pin, remove the {known_unfixed.ALLOWLIST_FILE} entry, and close "
                f"{entry.issue} (EG-SEC-32)"
            )
        elif availability.status == known_unfixed.FIX_UNKNOWN:
            errors.append(
                f"fix availability unknown for allowlisted {vuln_id} in {package} {version}: "
                f"the scanner data is missing or unparseable and cannot prove no fix exists; "
                f"investigate, then bump the pin or confirm and document the state in "
                f"{known_unfixed.ALLOWLIST_FILE} (EG-SEC-32)"
            )
    stale = known_unfixed.find_stale(entries, ECOSYSTEM, finding_keys)
    errors.extend(known_unfixed.stale_errors(stale, ECOSYSTEM))
    return errors


def main() -> int:
    """Run the dependency audit and evaluate findings against the allowlist.

    Returns:
        int: 0 when the audit is clean or skipped with empty state, 1 on
            findings, stale entries, or issue state failures, 2 on scanner,
            JSON shape, state schema, or issue infrastructure failure.
    """
    # Load and validate known-unfixed state BEFORE any early return so
    # malformed state fails closed and stale entries are detected even when
    # the manifest disappears.
    try:
        entries = known_unfixed.load_entries(REPO_ROOT)
    except ValueError as state_error:
        print(f"ERROR: cannot load known-unfixed state: {state_error}")
        return 2
    result = subprocess.run(
        ["git", "ls-files", "*requirements*.txt"], capture_output=True, text=True, cwd=REPO_ROOT
    )
    if result.returncode != 0:
        print(f"ERROR: git failed: {result.stderr.strip()}")
        return 2
    files = result.stdout.split()
    if not files:
        stale = known_unfixed.find_stale(entries, ECOSYSTEM, set())
        if stale:
            for error in known_unfixed.stale_errors(stale, ECOSYSTEM):
                print(f"ERROR: {error}")
            return 1
        print("SKIP: no requirements files found (EG-SEC-32).")
        return 0
    command = [sys.executable, "-m", "pip_audit", "-f", "json"]
    for name in files:
        command.extend(["-r", name])
    try:
        audit = subprocess.run(command, capture_output=True, text=True, cwd=REPO_ROOT, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as scan_error:
        print(f"ERROR: dependency audit scanner failed: {type(scan_error).__name__} (EG-SEC-32)")
        return 2
    if audit.returncode not in (0, 1):
        print(f"ERROR: dependency audit scanner failed (exit {audit.returncode}): {audit.stderr.strip()[:200]}")
        return 2
    try:
        audit_data: Any = json.loads(audit.stdout)
        if not isinstance(audit_data, dict):
            print("ERROR: pip-audit output must be a JSON object (EG-SEC-32)")
            return 2
        findings = collect_vulnerabilities(audit_data)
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
        f"Dependency audit clean: {len(findings)} vulnerabilities, "
        f"{len(entries)} known-unfixed entries (EG-SEC-32)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
