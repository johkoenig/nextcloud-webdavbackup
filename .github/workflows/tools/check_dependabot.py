# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Verify daily-or-weekly, ecosystem-grouped dependency updates (EG-SEC-31).

Usage:
    python3 .github/workflows/tools/check_dependabot.py
"""

import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]


def required_ecosystems(root: Path) -> set[str]:
    """Derive dependency ecosystems from the repository's actual manifests.

    Args:
        root (Path): Repository root.

    Returns:
        set[str]: Required Dependabot ecosystem names.
    """
    required = {"github-actions"}
    if (root / "composer.json").is_file():
        required.add("composer")
    if (root / "package.json").is_file():
        required.add("npm")
    if list(root.glob("*requirements*.txt")):
        required.add("pip")
    compose_root = root / "build" / "test-instance"
    if compose_root.is_dir() and list(compose_root.glob("*.yml")):
        required.add("docker")
    return required


def dependabot_errors(document: object, required: set[str]) -> list[str]:
    """Validate updater coverage, schedule, and minor/patch grouping.

    Args:
        document (object): Parsed Dependabot YAML document.
        required (set[str]): Ecosystems required by the repository manifests.

    Returns:
        list[str]: One error per missing or invalid updater contract.
    """
    if not isinstance(document, dict):
        return ["EG-SEC-31: Dependabot configuration must be a mapping"]
    updates = document.get("updates")
    if not isinstance(updates, list) or not updates:
        return ["EG-SEC-31: Dependabot needs at least one update configuration"]
    errors: list[str] = []
    ecosystems: set[str] = set()
    for index, update in enumerate(updates):
        label = f"updates[{index}]"
        if not isinstance(update, dict):
            errors.append(f"EG-SEC-31: {label} must be a mapping")
            continue
        ecosystem = update.get("package-ecosystem")
        if not isinstance(ecosystem, str) or not ecosystem:
            errors.append(f"EG-SEC-31: {label} needs a package ecosystem")
            continue
        ecosystems.add(ecosystem)
        schedule = update.get("schedule")
        interval = schedule.get("interval") if isinstance(schedule, dict) else None
        if interval not in {"daily", "weekly"}:
            errors.append(f"EG-SEC-31: {ecosystem} must update daily or weekly")
        groups = update.get("groups")
        group_list = list(groups.values()) if isinstance(groups, dict) else []
        if not any(
            isinstance(group, dict)
            and isinstance(group.get("update-types"), list)
            and {"minor", "patch"} <= set(group["update-types"])
            and "major" not in group["update-types"]
            for group in group_list
        ):
            errors.append(
                f"EG-SEC-31: {ecosystem} needs one minor/patch group with majors separate"
            )
    for ecosystem in sorted(required - ecosystems):
        errors.append(f"EG-SEC-31: missing updater for {ecosystem}")
    return errors


def main() -> int:
    """Run the Dependabot configuration contract.

    Returns:
        int: 0 when conforming, 1 on findings, 2 on read or YAML errors.
    """
    path = REPO_ROOT / ".github" / "dependabot.yml"
    try:
        document: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
        errors = dependabot_errors(document, required_ecosystems(REPO_ROOT))
    except (OSError, yaml.YAMLError) as error:
        print(f"ERROR: EG-SEC-31: cannot read Dependabot configuration: {error}")
        return 2
    for finding in errors:
        print(f"ERROR: {finding}")
    if errors:
        return 1
    print("Dependency updates are automated and grouped (EG-SEC-31).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
