# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Workflow hygiene checks (EG-CI-03, EG-CI-06).

EG-CI-03: every workflow declares a top-level `permissions:` block (least
privilege) and every actions/checkout step sets `persist-credentials: false`.
EG-CI-06: deployment workflows (filename starts with `deploy`) trigger only on
release tags, never on pushes to branches. Tag-creation workflows such as
`release-tag.yml` are not deployments and are out of scope for EG-CI-06.

Line-based scanning without a YAML dependency, consistent with the other
workflow checks in this repository.

Usage:
    python3 tools/check_workflow_hygiene.py --check permissions
    python3 tools/check_workflow_hygiene.py --check deployments
"""

import os
import re
import sys

WORKFLOWS_DIR = ".github/workflows"

CHECKOUT_PATTERN = re.compile(r"^\s*-?\s*uses:\s*actions/checkout@", re.MULTILINE)


def permissions_errors(content: str) -> list[str]:
    """Return EG-CI-03 errors for one workflow document."""
    errors = []
    if not re.search(r"^permissions:", content, re.MULTILINE):
        errors.append("missing top-level 'permissions:' block (EG-CI-03)")
    lines = content.splitlines()
    for index, line in enumerate(lines):
        if CHECKOUT_PATTERN.match(line):
            window = "\n".join(lines[index : index + 5])
            if "persist-credentials: false" not in window:
                errors.append(f"actions/checkout without 'persist-credentials: false' near line {index + 1} (EG-CI-03)")
    return errors


def deployment_errors(filename: str, content: str) -> list[str]:
    """Return EG-CI-06 errors for one workflow document."""
    if not filename.startswith("deploy"):
        return []
    errors = []
    if not re.search(r"^\s*tags:", content, re.MULTILINE):
        errors.append(f"{filename}: deployment workflow has no tag trigger (EG-CI-06)")
    if re.search(r"^\s*branches:", content, re.MULTILINE):
        errors.append(f"{filename}: deployment workflow triggers on branches (EG-CI-06)")
    return errors


def workflow_files() -> list[str]:
    """Return the workflow file paths of this repository."""
    if not os.path.isdir(WORKFLOWS_DIR):
        return []
    return [
        os.path.join(WORKFLOWS_DIR, name)
        for name in sorted(os.listdir(WORKFLOWS_DIR))
        if name.endswith((".yml", ".yaml"))
    ]


def main() -> int:
    """Run the requested hygiene check over all workflow files."""
    if len(sys.argv) != 3 or sys.argv[1] != "--check" or sys.argv[2] not in ("permissions", "deployments"):
        print("Usage: check_workflow_hygiene.py --check permissions|deployments")
        return 2
    check = sys.argv[2]
    errors = 0
    for path in workflow_files():
        with open(path, encoding="utf-8") as workflow_file:
            content = workflow_file.read()
        if check == "permissions":
            found = permissions_errors(content)
        else:
            found = deployment_errors(os.path.basename(path), content)
        for error in found:
            print(f"ERROR: {path}: {error}")
            errors += 1
    if errors:
        print(f"\n{errors} workflow hygiene error(s) found.")
        return 1
    print(f"Workflow hygiene check passed ({check}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
