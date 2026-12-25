# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Deployment trigger hygiene check (EG-DEV-11).

Deployment workflows (filename starts with `deploy`) trigger only on release
tags (`vX.Y.Z`), never on pushes to branches. Tag-creation workflows such as
`release-tag.yml` are not deployments and are out of scope. This check is a
repository-specific complement to the EG template's check_workflow_hygiene.py,
which covers permissions only (EG-SEC-22).

Line-based scanning without a YAML dependency, consistent with the other
workflow checks in this repository.

Usage:
    python3 .github/workflows/tools/check_workflow_deployments.py
"""

import os
import re
import sys

WORKFLOWS_DIR = ".github/workflows"


def deployment_errors(filename: str, content: str) -> list[str]:
    """Return EG-DEV-11 errors for one workflow document.

    Args:
        filename (str): Workflow file basename.
        content (str): Workflow document content.

    Returns:
        list[str]: One error per deployment trigger violation, empty for
            non-deployment workflows.
    """
    if not filename.startswith("deploy"):
        return []
    errors = []
    if not re.search(r"^\s*tags:", content, re.MULTILINE):
        errors.append(f"{filename}: deployment workflow has no tag trigger (EG-DEV-11)")
    if re.search(r"^\s*branches:", content, re.MULTILINE):
        errors.append(f"{filename}: deployment workflow triggers on branches (EG-DEV-11)")
    return errors


def workflow_files() -> list[str]:
    """Return the workflow file paths of this repository.

    Returns:
        list[str]: Sorted paths of all .yml/.yaml files in
            .github/workflows, empty when the directory does not exist.
    """
    if not os.path.isdir(WORKFLOWS_DIR):
        return []
    return [
        os.path.join(WORKFLOWS_DIR, name)
        for name in sorted(os.listdir(WORKFLOWS_DIR))
        if name.endswith((".yml", ".yaml"))
    ]


def main() -> int:
    """Run the deployment trigger check over all workflow files.

    Returns:
        int: 0 when clean, 1 on violations, 2 on usage error.
    """
    if len(sys.argv) != 1:
        print("Usage: check_workflow_deployments.py")
        return 2
    errors = 0
    for path in workflow_files():
        with open(path, encoding="utf-8") as workflow_file:
            content = workflow_file.read()
        for error in deployment_errors(os.path.basename(path), content):
            print(f"ERROR: {path}: {error}")
            errors += 1
    if errors:
        print(f"\n{errors} deployment trigger error(s) found.")
        return 1
    print("Deployment trigger hygiene check passed (EG-DEV-11).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
