# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Audit pip, Composer and npm dependencies with state-based handling (EG-SEC-32).

Fixable vulnerabilities must be handled by dependency updates. A vulnerability
without a fixed release can be carried only by a known-unfixed.json entry that
names its ecosystem, package, advisory, and open security-labeled issue. Every
run re-evaluates fix availability; an allowlisted finding with a fix fails.

Usage:
    python3 .github/workflows/tools/check_dependency_audit.py
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
ALLOWLIST_FILE = "known-unfixed.json"
ECOSYSTEMS = frozenset({"pip", "composer", "npm"})


def run_process(command: list[str], root: Path) -> subprocess.CompletedProcess[str]:
    """Run one bounded audit command without invoking a shell.

    Args:
        command (list[str]): Executable and arguments to run.
        root (Path): Repository root used as working directory.

    Returns:
        subprocess.CompletedProcess[str]: Captured process result.
    """
    return subprocess.run(
        command, capture_output=True, text=True, cwd=root, timeout=300
    )


def parse_object(text: str, source: str) -> dict[str, Any]:
    """Parse a JSON object or fail closed with a concise source name.

    Args:
        text (str): JSON document text.
        source (str): Scanner or file name used in the error.

    Returns:
        dict[str, Any]: Parsed JSON object.

    Raises:
        ValueError: When the document is malformed or not an object.
    """
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"{source} returned malformed JSON") from error
    if not isinstance(value, dict):
        raise ValueError(f"{source} did not return a JSON object")
    return value


def load_allowlist(root: Path) -> list[dict[str, Any]]:
    """Load and validate known-unfixed entries from the repository root.

    Args:
        root (Path): Repository root containing known-unfixed.json.

    Returns:
        list[dict[str, Any]]: Validated allowlist entries.

    Raises:
        ValueError: When the file or an entry has an invalid structure.
    """
    path = root / ALLOWLIST_FILE
    if not path.is_file():
        return []
    data = parse_object(path.read_text(encoding="utf-8"), ALLOWLIST_FILE)
    entries = data.get("entries")
    if not isinstance(entries, list):
        raise ValueError(f"{ALLOWLIST_FILE} must contain an 'entries' list")
    validated: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError(f"{ALLOWLIST_FILE} entries must be objects")
        for field in ("ecosystem", "package", "id", "issue"):
            if not isinstance(entry.get(field), str) or not entry[field]:
                raise ValueError(f"{ALLOWLIST_FILE} entry needs a non-empty '{field}'")
        if entry["ecosystem"] not in ECOSYSTEMS:
            raise ValueError(f"{ALLOWLIST_FILE} entry has an unsupported ecosystem")
        validated.append(entry)
    return validated


def collect_vulnerabilities(
    audit: dict[str, Any], ecosystem: str = "pip"
) -> list[dict[str, Any]]:
    """Flatten pip-audit JSON into normalized vulnerability records.

    Args:
        audit (dict[str, Any]): Parsed pip-audit JSON document.
        ecosystem (str): Ecosystem label stored in each record.

    Returns:
        list[dict[str, Any]]: Normalized vulnerability records.

    Raises:
        ValueError: When the audit structure contains invalid field types.
    """
    records: list[dict[str, Any]] = []
    dependencies = audit.get("dependencies", [])
    if not isinstance(dependencies, list):
        raise ValueError("pip-audit dependencies must be a list")
    for dependency in dependencies:
        if not isinstance(dependency, dict):
            raise ValueError("pip-audit dependency entries must be objects")
        vulnerabilities = dependency.get("vulns", [])
        if not isinstance(vulnerabilities, list):
            raise ValueError("pip-audit vulnerability entries must be a list")
        for vulnerability in vulnerabilities:
            if not isinstance(vulnerability, dict):
                raise ValueError("pip-audit vulnerabilities must be objects")
            fix_versions = vulnerability.get("fix_versions") or []
            if not isinstance(fix_versions, list):
                raise ValueError("pip-audit fix_versions must be a list")
            records.append(
                {
                    "ecosystem": ecosystem,
                    "package": str(dependency.get("name", "?")),
                    "version": str(dependency.get("version", "?")),
                    "id": str(vulnerability.get("id", "?")),
                    "fix_versions": [str(version) for version in fix_versions],
                }
            )
    return records


def collect_composer_vulnerabilities(
    audit: dict[str, Any], lock: dict[str, Any]
) -> list[dict[str, Any]]:
    """Normalize Composer advisories and join them to locked versions.

    Args:
        audit (dict[str, Any]): Parsed composer audit JSON document.
        lock (dict[str, Any]): Parsed composer.lock document.

    Returns:
        list[dict[str, Any]]: Normalized Composer vulnerability records.

    Raises:
        ValueError: When advisory or lock structures are invalid.
    """
    versions: dict[str, str] = {}
    for section in ("packages", "packages-dev"):
        packages = lock.get(section, [])
        if not isinstance(packages, list):
            raise ValueError(f"composer.lock {section} must be a list")
        for package in packages:
            if (
                isinstance(package, dict)
                and isinstance(package.get("name"), str)
                and isinstance(package.get("version"), str)
            ):
                versions[package["name"]] = package["version"]
    advisories = audit.get("advisories", {})
    if advisories == []:
        return []
    if not isinstance(advisories, dict):
        raise ValueError("Composer advisories must be an object")
    records: list[dict[str, Any]] = []
    for package, entries in advisories.items():
        if not isinstance(package, str) or not isinstance(entries, list):
            raise ValueError("Composer advisory package entries must be lists")
        for advisory in entries:
            if not isinstance(advisory, dict):
                raise ValueError("Composer advisories must be objects")
            identifier = (
                advisory.get("remoteId")
                or advisory.get("advisoryId")
                or advisory.get("cve")
                or "?"
            )
            affected = advisory.get("affectedVersions")
            if not isinstance(affected, str) or not affected:
                raise ValueError(
                    f"Composer advisory {identifier} has no affectedVersions constraint"
                )
            records.append(
                {
                    "ecosystem": "composer",
                    "package": package,
                    "version": versions.get(package, "?"),
                    "id": str(identifier),
                    "affected_versions": affected,
                    "fix_versions": [],
                }
            )
    return records


def npm_fix_versions(fix_available: Any) -> list[str]:
    """Normalize npm's fix-availability marker.

    Args:
        fix_available (Any): Boolean or object from an npm audit vulnerability.

    Returns:
        list[str]: A target version, or an explicit update-available marker.

    Raises:
        ValueError: When the marker has an unsupported structure.
    """
    if fix_available is False:
        return []
    if fix_available is True:
        return ["update available"]
    if not isinstance(fix_available, dict):
        raise ValueError("npm fixAvailable must be a boolean or object")
    version = fix_available.get("version")
    name = fix_available.get("name")
    if not isinstance(version, str) or not version:
        raise ValueError("npm fixAvailable object needs a non-empty version")
    if name is not None and not isinstance(name, str):
        raise ValueError("npm fixAvailable name must be a string")
    if isinstance(name, str) and name:
        return [f"{name}@{version}"]
    return [version]


def npm_locked_version(
    packages: dict[str, Any], package: str, nodes: list[str]
) -> str:
    """Resolve the locked version of an npm audit package.

    Args:
        packages (dict[str, Any]): The packages map from package-lock.json.
        package (str): Package name reported by npm audit.
        nodes (list[str]): Lockfile paths reported for the vulnerability.

    Returns:
        str: The exact locked version.

    Raises:
        ValueError: When the package is missing or its version is ambiguous.
    """
    for node in nodes:
        metadata = packages.get(node)
        if isinstance(metadata, dict):
            version = metadata.get("version")
            if isinstance(version, str):
                return version
    candidates: set[str] = set()
    for path, metadata in packages.items():
        if not isinstance(path, str) or not isinstance(metadata, dict):
            continue
        version = metadata.get("version")
        if path.rsplit("node_modules/", 1)[-1] == package and isinstance(version, str):
            candidates.add(version)
    if len(candidates) == 1:
        return next(iter(candidates))
    if not candidates:
        raise ValueError(f"npm audit package {package} is missing from package-lock.json")
    raise ValueError(f"npm audit package {package} has ambiguous locked versions")


def collect_npm_vulnerabilities(
    audit: dict[str, Any], lock: dict[str, Any]
) -> list[dict[str, Any]]:
    """Normalize npm advisories and join them to locked versions.

    String entries in npm's `via` arrays are references to another vulnerable
    package. Their advisory details are normalized from the referenced entry;
    an audit without any advisory details fails closed instead of passing.

    Args:
        audit (dict[str, Any]): Parsed npm audit JSON document.
        lock (dict[str, Any]): Parsed package-lock.json document.

    Returns:
        list[dict[str, Any]]: Normalized npm vulnerability records.

    Raises:
        ValueError: When the audit or lock structure is invalid.
    """
    vulnerabilities = audit.get("vulnerabilities", {})
    packages = lock.get("packages")
    if not isinstance(vulnerabilities, dict):
        raise ValueError("npm audit vulnerabilities must be an object")
    if not isinstance(packages, dict):
        raise ValueError("package-lock.json packages must be an object")
    records: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for package, entry in vulnerabilities.items():
        if not isinstance(package, str) or not isinstance(entry, dict):
            raise ValueError("npm audit vulnerability entries must be objects")
        via_entries = entry.get("via")
        nodes = entry.get("nodes", [])
        if not isinstance(via_entries, list):
            raise ValueError("npm audit via entries must be a list")
        if not isinstance(nodes, list) or not all(
            isinstance(node, str) for node in nodes
        ):
            raise ValueError("npm audit nodes must be a list of paths")
        if not all(isinstance(item, (dict, str)) for item in via_entries):
            raise ValueError("npm audit via entries must be objects or strings")
        if "fixAvailable" not in entry:
            raise ValueError("npm audit vulnerability needs fixAvailable")
        fix_versions = npm_fix_versions(entry["fixAvailable"])
        for advisory in (item for item in via_entries if isinstance(item, dict)):
            url = advisory.get("url")
            source = advisory.get("source")
            identifier = ""
            if isinstance(url, str) and url:
                identifier = url.rstrip("/").rsplit("/", 1)[-1]
            elif source is not None:
                identifier = str(source)
            if not identifier:
                raise ValueError("npm advisory needs a URL or source identifier")
            version = npm_locked_version(packages, package, nodes)
            key = (package, identifier, version)
            if key in seen:
                continue
            seen.add(key)
            records.append(
                {
                    "ecosystem": "npm",
                    "package": package,
                    "version": version,
                    "id": identifier,
                    "fix_versions": fix_versions,
                }
            )
    if vulnerabilities and not records:
        raise ValueError("npm audit reported vulnerabilities without advisory details")
    return records


def composer_fix_versions(
    record: dict[str, Any], versions: list[str], root: Path
) -> list[str]:
    """Evaluate fixed Composer releases with the pinned Composer Semver library.

    Args:
        record (dict[str, Any]): Normalized Composer vulnerability record.
        versions (list[str]): Available release names reported by Composer.
        root (Path): Repository root containing vendor/autoload.php.

    Returns:
        list[str]: Newer releases outside the advisory's affected constraint.

    Raises:
        ValueError: When the helper fails or returns an invalid response.
    """
    php = os.environ.get("PHP_BINARY", "php")
    helper = root / ".github" / "workflows" / "tools" / "composer_fix_versions.php"
    command = [
        php,
        str(helper),
        str(record["version"]),
        str(record["affected_versions"]),
        *versions,
    ]
    result = run_process(command, root)
    if result.returncode != 0:
        raise ValueError(f"Composer fix evaluation failed for {record['package']}")
    try:
        fixed = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Composer fix evaluation returned malformed JSON for {record['package']}"
        ) from error
    if not isinstance(fixed, list) or not all(
        isinstance(version, str) for version in fixed
    ):
        raise ValueError(
            f"Composer fix evaluation returned an invalid list for {record['package']}"
        )
    return fixed


def resolve_composer_fixes(records: list[dict[str, Any]], root: Path) -> None:
    """Populate fix versions for Composer records using available releases.

    Args:
        records (list[dict[str, Any]]): Normalized Composer vulnerability records.
        root (Path): Repository root containing composer.json and vendor/.

    Raises:
        ValueError: When Composer metadata or fix evaluation is unavailable.
    """
    composer = os.environ.get("COMPOSER_BINARY", "composer")
    available: dict[str, list[str]] = {}
    for record in records:
        package = str(record["package"])
        if package not in available:
            result = run_process(
                [composer, "show", package, "--all", "--format=json"], root
            )
            if result.returncode != 0:
                raise ValueError(f"Composer metadata is unavailable for {package}")
            document = parse_object(result.stdout, f"Composer metadata for {package}")
            versions = document.get("versions")
            if not isinstance(versions, list) or not all(
                isinstance(version, str) for version in versions
            ):
                raise ValueError(
                    f"Composer metadata has no valid versions list for {package}"
                )
            available[package] = versions
        record["fix_versions"] = composer_fix_versions(record, available[package], root)


def audit_errors(
    vulnerabilities: list[dict[str, Any]], allowlist: list[dict[str, Any]]
) -> list[str]:
    """Return state-handling errors for normalized vulnerability records.

    Args:
        vulnerabilities (list[dict[str, Any]]): Findings from all supported ecosystems.
        allowlist (list[dict[str, Any]]): Validated known-unfixed entries.

    Returns:
        list[str]: One error per unhandled finding or newly fixable allowlisted finding.
    """
    errors: list[str] = []
    for vulnerability in vulnerabilities:
        entry = next(
            (
                item
                for item in allowlist
                if item.get("ecosystem") == vulnerability["ecosystem"]
                and item.get("package") == vulnerability["package"]
                and item.get("id") == vulnerability["id"]
            ),
            None,
        )
        fixes = vulnerability["fix_versions"]
        label = f"{vulnerability['ecosystem']} {vulnerability['id']} in {vulnerability['package']} {vulnerability['version']}"
        if entry is None:
            if fixes:
                errors.append(
                    f"unhandled vulnerability {label} (fix versions: {', '.join(fixes)}); bump the pin (EG-SEC-32)"
                )
            else:
                errors.append(
                    f"unhandled vulnerability {label} without a fixed release; open a security-labeled issue and add it "
                    f"to {ALLOWLIST_FILE} (EG-SEC-32)"
                )
        elif fixes:
            errors.append(
                f"fix available for allowlisted {label}: {', '.join(fixes)}; bump the pin, remove the {ALLOWLIST_FILE} "
                f"entry, and close {entry['issue']} (EG-SEC-32)"
            )
    return errors


def main() -> int:
    """Run all dependency audits and evaluate their current fix state.

    Returns:
        int: 0 when clean or correctly allowlisted, 1 on findings, 2 on scanner or data failure.
    """
    root = REPO_ROOT
    try:
        listed = run_process(
            ["git", "ls-files", "*requirements*.txt", "composer.lock", "package-lock.json"], root
        )
        if listed.returncode != 0:
            print(f"ERROR: git failed: {listed.stderr.strip()}")
            return 2
        files = listed.stdout.split()
        requirements = [name for name in files if "requirements" in Path(name).name]
        has_composer = "composer.lock" in files
        has_npm = "package-lock.json" in files
        if not requirements and not has_composer and not has_npm:
            print("SKIP: no supported dependency manifests found (EG-SEC-32).")
            return 0
        allowlist = load_allowlist(root)
        findings: list[dict[str, Any]] = []
        if requirements:
            command = [sys.executable, "-m", "pip_audit", "-f", "json"]
            for name in requirements:
                command.extend(["-r", name])
            result = run_process(command, root)
            if result.returncode not in (0, 1):
                print(f"ERROR: pip-audit failed with exit {result.returncode}")
                return 2
            findings.extend(
                collect_vulnerabilities(parse_object(result.stdout, "pip-audit"))
            )
        if has_composer:
            composer = os.environ.get("COMPOSER_BINARY", "composer")
            result = run_process(
                [composer, "audit", "--locked", "--format=json", "--no-interaction"],
                root,
            )
            if result.returncode not in (0, 1):
                print(f"ERROR: Composer audit failed with exit {result.returncode}")
                return 2
            audit = parse_object(result.stdout, "Composer audit")
            lock = parse_object(
                (root / "composer.lock").read_text(encoding="utf-8"), "composer.lock"
            )
            composer_findings = collect_composer_vulnerabilities(audit, lock)
            resolve_composer_fixes(composer_findings, root)
            findings.extend(composer_findings)
        if has_npm:
            npm = os.environ.get("NPM_BINARY", "npm")
            result = run_process(
                [npm, "audit", "--package-lock-only", "--json"], root
            )
            if result.returncode not in (0, 1):
                print(f"ERROR: npm audit failed with exit {result.returncode}")
                return 2
            npm_audit = parse_object(result.stdout, "npm audit")
            npm_lock = parse_object(
                (root / "package-lock.json").read_text(encoding="utf-8"),
                "package-lock.json",
            )
            findings.extend(collect_npm_vulnerabilities(npm_audit, npm_lock))
        errors = audit_errors(findings, allowlist)
    except (OSError, subprocess.TimeoutExpired, ValueError) as error:
        print(
            f"ERROR: dependency audit could not be evaluated: {type(error).__name__}: {error}"
        )
        return 2
    for finding in errors:
        print(f"ERROR: {finding}")
    if errors:
        return 1
    print(
        f"Dependency audit clean: {len(findings)} findings, {len(allowlist)} known-unfixed entries "
        f"across pip, Composer and npm (EG-SEC-32)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
