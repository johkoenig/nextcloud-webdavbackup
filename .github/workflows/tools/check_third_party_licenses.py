# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Verify dependency and external-source license provenance (EG-LAW-21).

The inventory uses one Markdown table row per exact name and version with the
columns Dependency, Version, License, and Provenance. Python requirements,
Composer's complete lockfile, workflow actions and runtimes, container images,
and the pinned Engineering Guidelines source are checked against that table.
Composer rows must also preserve the locked license expression and source URL.

Usage:
    python3 .github/workflows/tools/check_third_party_licenses.py
"""

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
LICENSES_FILE = "THIRD-PARTY-LICENSES.md"


@dataclass(frozen=True)
class Dependency:
    """One exact third-party dependency and its expected provenance.

    Attributes:
        name (str): Package, action, image, runtime, or source name.
        version (str): Exact version, revision, or digest.
        license (str | None): Expected SPDX expression when authoritative metadata provides it.
        provenance (str | None): Expected source URL when authoritative metadata provides it.
    """

    name: str
    version: str
    license: str | None = None
    provenance: str | None = None


def declared_dependencies(text: str) -> list[Dependency]:
    """Parse exact pins from a Python requirements file.

    Args:
        text (str): Requirements file content.

    Returns:
        list[Dependency]: Direct Python dependencies with exact versions.

    Raises:
        ValueError: When a non-comment requirement is not hard-pinned.
    """
    dependencies: list[Dependency] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.fullmatch(
            r"([A-Za-z0-9_.-]+)(?:\[[A-Za-z0-9_,.-]+\])?==([^\s;]+)(?:\s*;.*)?",
            stripped,
        )
        if match is None:
            raise ValueError(f"requirement is not an exact pin: {stripped}")
        dependencies.append(Dependency(match.group(1), match.group(2)))
    return dependencies


def composer_dependencies(lock: dict[str, Any]) -> list[Dependency]:
    """Read every production and development package from Composer's lockfile.

    Args:
        lock (dict[str, Any]): Parsed composer.lock document.

    Returns:
        list[Dependency]: Locked packages with license and source metadata.

    Raises:
        ValueError: When package metadata is incomplete.
    """
    dependencies: list[Dependency] = []
    for section in ("packages", "packages-dev"):
        packages = lock.get(section, [])
        if not isinstance(packages, list):
            raise ValueError(f"composer.lock {section} must be a list")
        for package in packages:
            if not isinstance(package, dict):
                raise ValueError("Composer package entries must be objects")
            name = package.get("name")
            version = package.get("version")
            licenses = package.get("license")
            source = package.get("source")
            if (
                not isinstance(name, str)
                or not isinstance(version, str)
                or not isinstance(licenses, list)
                or not licenses
            ):
                raise ValueError(
                    f"Composer package has incomplete name, version, or license metadata: {name}"
                )
            if not all(isinstance(item, str) for item in licenses):
                raise ValueError(f"Composer package {name} has an invalid license list")
            provenance = source.get("url") if isinstance(source, dict) else None
            dist = package.get("dist")
            if provenance is None and isinstance(dist, dict):
                provenance = dist.get("url")
            if not isinstance(provenance, str):
                raise ValueError(f"Composer package {name} has no source or dist URL")
            dependencies.append(
                Dependency(name, version, " OR ".join(licenses), provenance)
            )
    return dependencies


def has_trusted_rclone_download_host(raw_text: str) -> bool:
    """Return whether a URL uses the exact rclone download host or its subdomain.

    Args:
        raw_text (str): Workflow or Compose text containing possible download URLs.

    Returns:
        bool: True only for `downloads.rclone.org` or a true subdomain of it.
    """
    for candidate in re.findall(r"https?://[^\s\"'<>]+", raw_text):
        host = urlparse(candidate).hostname
        if host and (
            host == "downloads.rclone.org"
            or host.endswith(".downloads.rclone.org")
        ):
            return True
    return False


def workflow_dependencies(text: str) -> list[Dependency]:
    """Extract pinned external sources used by workflows and Compose files.

    Args:
        text (str): Workflow or Compose YAML content.

    Returns:
        list[Dependency]: Unique exact action, runtime, tool, image, and source pins.

    Raises:
        ValueError: When an rclone download has no exact pinned version.
    """
    found: dict[tuple[str, str], Dependency] = {}

    def add(name: str, version: str) -> None:
        found[(name.lower(), version)] = Dependency(name, version)

    for match in re.finditer(
        r"uses:\s*([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)@([0-9a-f]{40})", text
    ):
        add(match.group(1), match.group(2))
    for match in re.finditer(r"npx\s+--yes\s+(\S+)", text):
        package = match.group(1)
        if "@" in package[1:]:
            name, version = package.rsplit("@", 1)
            add(name, version)
    for line in text.splitlines():
        if "pip" in line and "install" in line:
            for match in re.finditer(r"([A-Za-z0-9_.-]+)==([0-9A-Za-z.!+_-]+)", line):
                add(match.group(1), match.group(2))
    for match in re.finditer(r"image:\s*([^\s@]+)@sha256:([0-9a-f]{64})", text):
        add(match.group(1), f"sha256:{match.group(2)}")
    for pattern, name in (
        (r"python-version:\s*[\"']?([0-9.]+)", "python"),
        (r"node-version:\s*[\"']?([0-9.]+)", "node"),
        (r"php-versions?:\s*[\"']?([0-9.]+)", "php"),
        (r"tools:\s*composer:([0-9.]+)", "composer"),
        (r"runs-on:\s*ubuntu-([0-9.]+)", "ubuntu"),
        (r"server-versions:\s*[\"']([^\"']+)[\"']", "nextcloud/server"),
    ):
        for match in re.finditer(pattern, text):
            add(name, match.group(1))
    if has_trusted_rclone_download_host(text):
        rclone_match = re.search(
            r"RCLONE_PINNED_VERSION:\s*[\"']([0-9.]+)[\"']", text
        )
        if rclone_match is None:
            raise ValueError("rclone downloads require RCLONE_PINNED_VERSION")
        add("rclone", rclone_match.group(1))
    return sorted(
        found.values(),
        key=lambda dependency: (dependency.name.lower(), dependency.version),
    )


def engineering_guidelines_dependency(config: dict[str, Any]) -> Dependency:
    """Derive the adapted-source tag from the authoritative consumer config.

    Args:
        config (dict[str, Any]): Parsed .eg.yaml document.

    Returns:
        Dependency: Engineering Guidelines version tag with its MIT license and source.

    Raises:
        ValueError: When the repository URL or semantic version is missing or invalid.
    """
    repository = config.get("guidelines_repository")
    raw_version = config.get("guidelines_version")
    if not isinstance(repository, str) or re.fullmatch(
        r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository
    ) is None:
        raise ValueError("guidelines_repository must be an exact GitHub repository URL")
    if not isinstance(raw_version, str):
        raise ValueError("guidelines_version must be a string")
    version = raw_version.removeprefix("v")
    if re.fullmatch(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?", version) is None:
        raise ValueError("guidelines_version must be an exact semantic version")
    source = f"{repository}/tree/v{version}/rules"
    return Dependency("engineering-guidelines", version, "MIT", source)


def normalize_cell(text: str) -> str:
    """Normalize a Markdown table cell for exact identity comparisons.

    Args:
        text (str): Raw table cell.

    Returns:
        str: Cell text without surrounding whitespace, backticks, or link targets.
    """
    value = text.strip()
    link = re.fullmatch(r"\[([^]]+)]\([^)]+\)", value)
    if link:
        value = link.group(1)
    return value.strip().strip("`").strip()


def normalize_license(text: str) -> str:
    """Normalize an SPDX expression for authoritative metadata comparison.

    Args:
        text (str): License expression from the inventory or lockfile.

    Returns:
        str: Lowercase expression without whitespace.
    """
    return re.sub(r"\s+", "", text).lower()


def parse_inventory(text: str) -> dict[tuple[str, str], tuple[str, str]]:
    """Parse exact name/version rows from the license inventory table.

    Args:
        text (str): THIRD-PARTY-LICENSES.md content.

    Returns:
        dict[tuple[str, str], tuple[str, str]]: Lowercase name/version to license/provenance cells.
    """
    rows: dict[tuple[str, str], tuple[str, str]] = {}
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        name = normalize_cell(cells[0])
        if name.lower() == "dependency" or set(name) <= {"-", ":"}:
            continue
        rows[(name.lower(), normalize_cell(cells[1]))] = (
            normalize_cell(cells[2]),
            cells[3],
        )
    return rows


def license_errors(dependencies: list[Dependency], licenses_text: str) -> list[str]:
    """Return missing or inaccurate inventory rows for exact dependencies.

    Args:
        dependencies (list[Dependency]): Dependencies collected from authoritative manifests.
        licenses_text (str): Content of THIRD-PARTY-LICENSES.md.

    Returns:
        list[str]: One error per missing row, missing field, or metadata mismatch.
    """
    rows = parse_inventory(licenses_text)
    errors: list[str] = []
    for dependency in dependencies:
        key = (dependency.name.lower(), dependency.version)
        label = f"{dependency.name} {dependency.version}"
        row = rows.get(key)
        if row is None:
            errors.append(
                f"dependency '{label}' is not listed with its exact version in {LICENSES_FILE} (EG-LAW-21)"
            )
            continue
        license_name, provenance = row
        if not license_name:
            errors.append(
                f"dependency '{label}' has no license in {LICENSES_FILE} (EG-LAW-21)"
            )
        if not provenance or not re.search(r"https?://", provenance):
            errors.append(
                f"dependency '{label}' has no source provenance in {LICENSES_FILE} (EG-LAW-21)"
            )
        if dependency.license is not None:
            if normalize_license(license_name) != normalize_license(dependency.license):
                errors.append(
                    f"dependency '{label}' license {license_name!r} does not match locked {dependency.license!r} (EG-LAW-21)"
                )
        if (
            dependency.provenance is not None
            and dependency.provenance not in provenance
        ):
            errors.append(
                f"dependency '{label}' provenance does not contain {dependency.provenance} (EG-LAW-21)"
            )
    return errors


def main() -> int:
    """Check all manifest, lockfile, workflow, and adapted-source dependencies.

    Returns:
        int: 0 when the inventory is complete, 1 on findings, 2 on read or parse failure.
    """
    try:
        result = subprocess.run(
            [
                "git",
                "ls-files",
                "*requirements*.txt",
                "composer.lock",
                ".github/workflows/*.yml",
                ".github/workflows/*.yaml",
                "build/test-instance/*.yml",
                "build/test-instance/local-docker/*.yml",
                ".eg.yaml",
            ],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
        )
        if result.returncode != 0:
            print(f"ERROR: git failed: {result.stderr.strip()}")
            return 2
        files = result.stdout.split()
        if not files:
            print(
                "SKIP: no dependency manifests or external-source pins found (EG-LAW-21)."
            )
            return 0
        licenses_path = REPO_ROOT / LICENSES_FILE
        if not licenses_path.is_file():
            print(f"ERROR: {LICENSES_FILE} is missing (EG-LAW-21)")
            return 1
        dependencies: list[Dependency] = []
        for name in files:
            path = REPO_ROOT / name
            text = path.read_text(encoding="utf-8")
            if "requirements" in path.name:
                dependencies.extend(declared_dependencies(text))
            elif name == "composer.lock":
                dependencies.extend(composer_dependencies(json.loads(text)))
            elif name == ".eg.yaml":
                config = yaml.safe_load(text)
                if not isinstance(config, dict):
                    print("ERROR: cannot evaluate third-party inventory: .eg.yaml root must be a mapping")
                    return 2
                dependencies.append(engineering_guidelines_dependency(config))
            elif path.suffix in (".yml", ".yaml"):
                dependencies.extend(workflow_dependencies(text))
        unique = list(
            {(item.name.lower(), item.version): item for item in dependencies}.values()
        )
        errors = license_errors(unique, licenses_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(
            f"ERROR: cannot evaluate third-party inventory: {type(error).__name__}: {error}"
        )
        return 2
    for finding in errors:
        print(f"ERROR: {finding}")
    if errors:
        return 1
    print(
        f"All {len(unique)} exact dependencies and external sources have license provenance (EG-LAW-21)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
