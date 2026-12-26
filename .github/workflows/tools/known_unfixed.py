# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Shared known-unfixed state validation for EG-SEC-32 audit gates.

Both dependency-audit gates (pip via check_dependency_audit.py and Composer
via check_composer_audit.py) read the same known-unfixed.json at the
repository root. This module provides the single shared implementation for:

- Schema validation: every entry must be an object with nonempty string
  fields `ecosystem` (`pip` or `composer`), `id`, `package`, `version`,
  `issue`, and `reason`. Malformed entries fail closed (ValueError); they
  are never silently discarded.
- Matching: an allowlist entry authorizes a finding only when ecosystem,
  id, package, AND version all match, so one ecosystem or version cannot
  authorize another.
- Stale detection: entries for one ecosystem that match no current finding
  of that ecosystem are reported so they can be removed and their issue
  closed. Entries of the other ecosystem are ignored (the shared file
  serves two independent CI jobs).
- Issue verification: when entries exist, each referenced issue is checked
  through the GitHub API to be open and carry the `security` label. Empty
  state requires no network access. API and configuration errors fail
  closed. Issue titles, bodies, and contributor identities are never
  printed.
- Fix-availability tri-state: a strict `<X` upper bound in an
  affected-version constraint identifies X as a fix. Inclusive upper bounds
  (`<=X`), wildcards, exact-version constraints, and unrecognized syntax
  yield UNKNOWN, which must never be treated as proof that no fix exists.

Usage (imported by the audit gates, not run directly):
    from known_unfixed import load_entries, find_match, find_stale, ...
"""

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, NamedTuple

ALLOWLIST_FILE = "known-unfixed.json"
REQUIRED_FIELDS = ("ecosystem", "id", "package", "version", "issue", "reason")
VALID_ECOSYSTEMS = frozenset({"pip", "composer"})
ISSUE_REF_PATTERN = re.compile(r"^#\d+$|^https://github\.com/[^/\s]+/[^/\s]+/issues/\d+$")
SECURITY_LABEL = "security"


class FixAvailability(NamedTuple):
    """Tri-state fix-availability result for one vulnerability finding.

    Attributes:
        status (str): One of "available", "none", or "unknown".
        fix_versions (list[str]): Identified fix versions when status is
            "available"; empty otherwise.
    """

    status: str
    fix_versions: list[str]


FIX_AVAILABLE = "available"
FIX_NONE = "none"
FIX_UNKNOWN = "unknown"


class KnownUnfixedEntry(NamedTuple):
    """One validated known-unfixed entry from known-unfixed.json.

    Attributes:
        ecosystem (str): Either "pip" or "composer".
        id (str): Vulnerability identifier (for example GHSA or PKSA id).
        package (str): Package name in the ecosystem's naming scheme.
        version (str): Locked or audited version carrying the vulnerability.
        issue (str): Issue reference ("#123" or a GitHub issue URL).
        reason (str): Human-readable justification for carrying the entry.
    """

    ecosystem: str
    id: str
    package: str
    version: str
    issue: str
    reason: str


def _parse_issue_number(issue: str) -> int | None:
    """Extract the issue number from an issue reference.

    Args:
        issue (str): Issue reference in "#123" or GitHub issue URL form.

    Returns:
        int | None: The issue number, or None when the reference is invalid.
    """
    match = ISSUE_REF_PATTERN.match(issue.strip())
    if not match:
        return None
    digits = re.search(r"(\d+)$", issue.strip())
    return int(digits.group(1)) if digits else None


def load_entries(root: Path) -> list[KnownUnfixedEntry]:
    """Load and validate every known-unfixed entry; fail closed on malformation.

    Args:
        root (Path): Repository root containing known-unfixed.json.

    Returns:
        list[KnownUnfixedEntry]: Validated entries. A missing file or an
            empty "entries" list yields an empty list.

    Raises:
        ValueError: When the file exists but is malformed: not a JSON object,
            missing "entries" list, non-dict entry, missing or empty required
            field, invalid ecosystem, or invalid issue reference.
    """
    path = root / ALLOWLIST_FILE
    if not path.is_file():
        return []
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{ALLOWLIST_FILE} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{ALLOWLIST_FILE} must contain a JSON object")
    raw_entries = data.get("entries")
    if not isinstance(raw_entries, list):
        raise ValueError(f"{ALLOWLIST_FILE} must contain an 'entries' list")
    entries: list[KnownUnfixedEntry] = []
    for index, raw in enumerate(raw_entries):
        if not isinstance(raw, dict):
            raise ValueError(f"{ALLOWLIST_FILE} entry {index} must be an object, got {type(raw).__name__}")
        for field in REQUIRED_FIELDS:
            value = raw.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{ALLOWLIST_FILE} entry {index} field '{field}' must be a nonempty string")
        ecosystem = raw["ecosystem"].strip()
        if ecosystem not in VALID_ECOSYSTEMS:
            raise ValueError(
                f"{ALLOWLIST_FILE} entry {index} field 'ecosystem' must be one of {sorted(VALID_ECOSYSTEMS)}, "
                f"got '{ecosystem}'"
            )
        issue = raw["issue"].strip()
        if _parse_issue_number(issue) is None:
            raise ValueError(f"{ALLOWLIST_FILE} entry {index} field 'issue' is not a valid issue reference: '{issue}'")
        entries.append(
            KnownUnfixedEntry(
                ecosystem=ecosystem,
                id=raw["id"].strip(),
                package=raw["package"].strip(),
                version=raw["version"].strip(),
                issue=issue,
                reason=raw["reason"].strip(),
            )
        )
    return entries


def find_match(
    entries: list[KnownUnfixedEntry],
    ecosystem: str,
    vuln_id: str,
    package: str,
    version: str,
) -> KnownUnfixedEntry | None:
    """Find the entry authorizing one finding; all four keys must match.

    Args:
        entries (list[KnownUnfixedEntry]): Validated known-unfixed entries.
        ecosystem (str): Ecosystem of the finding ("pip" or "composer").
        vuln_id (str): Vulnerability identifier of the finding.
        package (str): Package name of the finding.
        version (str): Locked or audited version of the finding.

    Returns:
        KnownUnfixedEntry | None: The matching entry, or None when no entry
            matches all of ecosystem, id, package, and version.
    """
    for entry in entries:
        if (
            entry.ecosystem == ecosystem
            and entry.id == vuln_id
            and entry.package == package
            and entry.version == version
        ):
            return entry
    return None


def find_stale(
    entries: list[KnownUnfixedEntry],
    ecosystem: str,
    finding_keys: set[tuple[str, str, str]],
) -> list[KnownUnfixedEntry]:
    """Find entries of one ecosystem that match no current finding.

    Args:
        entries (list[KnownUnfixedEntry]): Validated known-unfixed entries.
        ecosystem (str): Ecosystem whose entries are checked ("pip" or
            "composer"). Entries of other ecosystems are ignored.
        finding_keys (set[tuple[str, str, str]]): Set of (id, package,
            version) tuples for current findings of this ecosystem.

    Returns:
        list[KnownUnfixedEntry]: Entries of this ecosystem whose
            (id, package, version) is not in finding_keys.
    """
    stale = []
    for entry in entries:
        if entry.ecosystem != ecosystem:
            continue
        if (entry.id, entry.package, entry.version) not in finding_keys:
            stale.append(entry)
    return stale


def stale_errors(stale: list[KnownUnfixedEntry], ecosystem: str) -> list[str]:
    """Build error messages for stale known-unfixed entries.

    Args:
        stale (list[KnownUnfixedEntry]): Stale entries from find_stale.
        ecosystem (str): Ecosystem name used in the message.

    Returns:
        list[str]: One error per stale entry with removal instructions.
            Issue references are printed as plain references only; no issue
            titles, bodies, or contributor identities are included.
    """
    errors = []
    for entry in stale:
        errors.append(
            f"stale known-unfixed entry for {ecosystem} {entry.id} in {entry.package} {entry.version} "
            f"no longer matches a current finding: remove the entry from {ALLOWLIST_FILE} "
            f"and close {entry.issue} (EG-SEC-32)"
        )
    return errors


def _api_get_json(path: str, token: str, repo: str) -> dict[str, Any]:
    """Call the GitHub REST API GET endpoint and return the parsed object.

    Args:
        path (str): API path appended to the repository URL, for example
            "/issues/42".
        token (str): GitHub token used as the bearer credential.
        repo (str): Repository in "owner/name" form.

    Returns:
        dict[str, Any]: Parsed JSON response object.

    Raises:
        ValueError: On network, HTTP, JSON decoding, or non-object response
            errors.
    """
    url = f"https://api.github.com/repos/{repo}{path}"
    request = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8")
    except (urllib.error.URLError, OSError) as exc:
        raise ValueError(f"GitHub API request failed: {type(exc).__name__}") from exc
    try:
        parsed: Any = json.loads(body) if body else None
    except json.JSONDecodeError as exc:
        raise ValueError(f"GitHub API returned invalid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError("GitHub API response is not a JSON object")
    return parsed


def verify_issues(entries: list[KnownUnfixedEntry]) -> list[str]:
    """Verify through the GitHub API that each referenced issue qualifies.

    Each issue must be open and carry the "security" label. Empty entry
    lists return no errors without any network access. Configuration or API
    errors fail closed. Only issue numbers, states, and label names are
    inspected; titles, bodies, and contributor identities are never printed.

    Args:
        entries (list[KnownUnfixedEntry]): Validated known-unfixed entries.

    Returns:
        list[str]: One error per unqualified issue or configuration/API
            failure. Empty when every issue is open and security-labeled, or
            when there are no entries.
    """
    if not entries:
        return []
    token = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if not token or not repo:
        return [
            "ERROR: GitHub token or repository missing; set GITHUB_TOKEN with 'issues: read' "
            "permission and GITHUB_REPOSITORY to verify known-unfixed issue state (EG-SEC-32)"
        ]
    errors: list[str] = []
    seen: set[int] = set()
    for entry in entries:
        number = _parse_issue_number(entry.issue)
        if number is None or number in seen:
            continue
        seen.add(number)
        try:
            issue_data = _api_get_json(f"/issues/{number}", token, repo)
        except ValueError as exc:
            errors.append(f"ERROR: cannot verify issue #{number} state: {exc} (EG-SEC-32)")
            continue
        state = issue_data.get("state")
        if state != "open":
            errors.append(
                f"known-unfixed issue #{number} is not open (state: {state}); "
                f"reopen it or remove the {ALLOWLIST_FILE} entry (EG-SEC-32)"
            )
        labels = issue_data.get("labels")
        label_names: list[str] = []
        if isinstance(labels, list):
            for label in labels:
                if isinstance(label, dict):
                    name = label.get("name")
                    if isinstance(name, str):
                        label_names.append(name)
                elif isinstance(label, str):
                    label_names.append(label)
        if SECURITY_LABEL not in label_names:
            errors.append(
                f"known-unfixed issue #{number} lacks the '{SECURITY_LABEL}' label; "
                f"add it or remove the {ALLOWLIST_FILE} entry (EG-SEC-32)"
            )
    return errors


def fix_availability_from_constraint(constraint: str) -> FixAvailability:
    """Evaluate fix availability from a Composer affectedVersions constraint.

    Only a strict `<X` upper bound identifies X as a fix version. Inclusive
    upper bounds (`<=X`), wildcards (`1.0.*`), exact-version constraints,
    and unrecognized syntax yield FIX_UNKNOWN, which must never be treated
    as proof that no fix exists. A constraint with only lower bounds and no
    upper bound at all (for example `>=1.0`) yields FIX_NONE.

    Args:
        constraint (str): Composer semver constraint, for example ">=1.0,<1.2.3".

    Returns:
        FixAvailability: Tri-state result with status and identified fix
            versions.
    """
    if not constraint or not constraint.strip():
        return FixAvailability(FIX_UNKNOWN, [])
    fix_versions: list[str] = []
    saw_recognized_comparator = False
    saw_unrecognized = False
    for part in constraint.split("|"):
        for comparator in part.split(","):
            token = comparator.strip()
            if not token:
                continue
            strict_upper = re.match(r"^<\s*([0-9][0-9A-Za-z.\-]*)$", token)
            if strict_upper:
                fix_versions.append(strict_upper.group(1))
                saw_recognized_comparator = True
                continue
            lower_or_other = re.match(r"^>={0,1}\s*[0-9]", token) or re.match(r"^>\s*[0-9]", token)
            if lower_or_other:
                saw_recognized_comparator = True
                continue
            # <=X, =X, X (exact), 1.0.*, ^X, ~X, and anything unrecognized.
            saw_unrecognized = True
    if fix_versions:
        return FixAvailability(FIX_AVAILABLE, fix_versions)
    if saw_unrecognized:
        return FixAvailability(FIX_UNKNOWN, [])
    if saw_recognized_comparator:
        return FixAvailability(FIX_NONE, [])
    return FixAvailability(FIX_UNKNOWN, [])


def fix_availability_from_pip(fix_versions_raw: Any) -> FixAvailability:
    """Evaluate fix availability from a pip-audit fix_versions field.

    Args:
        fix_versions_raw (Any): The raw "fix_versions" value from pip-audit
            JSON output for one vulnerability.

    Returns:
        FixAvailability: FIX_AVAILABLE with the listed versions when the
            field is a nonempty list of strings; FIX_NONE when it is an
            empty list; FIX_UNKNOWN when the field is missing, null, or not
            a list of strings (never treated as proof of no fix).
    """
    if fix_versions_raw is None:
        return FixAvailability(FIX_UNKNOWN, [])
    if not isinstance(fix_versions_raw, list):
        return FixAvailability(FIX_UNKNOWN, [])
    versions: list[str] = []
    for item in fix_versions_raw:
        if not isinstance(item, str):
            return FixAvailability(FIX_UNKNOWN, [])
        versions.append(item)
    if versions:
        return FixAvailability(FIX_AVAILABLE, versions)
    return FixAvailability(FIX_NONE, [])
