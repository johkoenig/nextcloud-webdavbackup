# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Audit declared Python dependencies for known vulnerabilities (EG-SEC-32).

Adapted from the EG template's check_dependency_audit.py (MIT). The pip-audit
scanner invocation and JSON flattening are retained; the known-unfixed state
handling is replaced by the shared known_unfixed module, which adds strict
schema validation (ecosystem, id, package, version, issue, reason), matching
by ecosystem + id + package + version, stale-entry detection, GitHub issue
state and security-label verification, and a fail-closed fix-availability
tri-state. A missing or malformed fix_versions field is never treated as
proof that no fix exists.

Runs pip-audit (pinned in requirements-ci.txt) over every git-tracked
requirements file and evaluates the findings against the known-unfixed list
at the repository root (known-unfixed.json):

- A vulnerability with an available fix must be fixed by bumping the pin
  (the dependency updater handles this per EG-SEC-31).
- A vulnerability without an available fix may be carried on the
  known-unfixed list, whose entries reference their security-labeled issue.
- An allowlisted vulnerability that now has a fix available, or whose fix
  availability is unknown, is reported: the pin must be bumped, the list
  entry removed, and the issue closed.
- Stale entries that no longer match a current pip finding are reported.
- When entries exist, each referenced issue is verified through the GitHub
  API to be open and carry the "security" label.

The gate re-evaluates fix availability on every run. Scanner, state, or
infrastructure failures fail closed (exit 2). When no requirements file
exists (for example in a fresh template project), the check skips.

Usage:
    python3 .github/workflows/tools/check_dependency_audit.py

Environment (only when known-unfixed entries exist):
    GITHUB_TOKEN       Token with "issues: read" permission.
    GITHUB_REPOSITORY  Repository in "owner/name" form.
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
    """
    records = []
    for dependency in audit.get("dependencies", []):
        if not isinstance(dependency, dict):
            continue
        vulns = dependency.get("vulns")
        if not isinstance(vulns, list):
            continue
        for vuln in vulns:
            if not isinstance(vuln, dict):
                continue
            fix_availability = known_unfixed.fix_availability_from_pip(vuln.get("fix_versions"))
            records.append(
                {
                    "package": dependency.get("name", "?"),
                    "version": dependency.get("version", "?"),
                    "id": vuln.get("id", "?"),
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
        int: 0 when the audit is clean or skipped, 1 on findings, 2 on
            scanner, state, or issue-verification failure.
    """
    result = subprocess.run(
        ["git", "ls-files", "*requirements*.txt"], capture_output=True, text=True, cwd=REPO_ROOT
    )
    if result.returncode != 0:
        print(f"ERROR: git failed: {result.stderr.strip()}")
        return 2
    files = result.stdout.split()
    if not files:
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
        f"Dependency audit clean: {len(findings)} vulnerabilities, "
        f"{len(entries)} known-unfixed entries (EG-SEC-32)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
