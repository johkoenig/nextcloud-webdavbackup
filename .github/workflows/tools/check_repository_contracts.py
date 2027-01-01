# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Check repository documents with one explicit command per EG rule.

Usage:
    python3 .github/workflows/tools/check_repository_contracts.py <contract>

Contracts: templates (DEV-51), audience-docs (DOC-20), license (LAW-10), and
security (SEC-30).
"""

import sys
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parents[3]


def _nonempty_file(root: Path, relative: str) -> bool:
    """Return whether a repository file exists and has non-whitespace content.

    Args:
        root (Path): Repository root.
        relative (str): Repository-relative file path.

    Returns:
        bool: True when the file exists and contains visible content.
    """
    path = root / relative
    return path.is_file() and bool(path.read_text(encoding="utf-8").strip())


def template_errors(root: Path) -> list[str]:
    """Check issue and pull request templates and their guiding sections.

    Args:
        root (Path): Repository root.

    Returns:
        list[str]: One error per missing or incomplete template contract.
    """
    errors: list[str] = []
    issue_dir = root / ".github" / "ISSUE_TEMPLATE"
    issue_templates = sorted(issue_dir.glob("*.md")) if issue_dir.is_dir() else []
    if not issue_templates:
        errors.append("EG-DEV-51: .github/ISSUE_TEMPLATE/ needs at least one Markdown template")
    for path in issue_templates:
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---\n") or "\ntype:" not in text or "\nlabels:" not in text:
            errors.append(f"EG-DEV-51: {path.name} needs type and labels frontmatter")
        if len(text.split("---", 2)) < 3 or not text.split("---", 2)[2].strip():
            errors.append(f"EG-DEV-51: {path.name} needs guidance below its frontmatter")
    pull_request = root / ".github" / "PULL_REQUEST_TEMPLATE.md"
    if not pull_request.is_file():
        errors.append("EG-DEV-51: .github/PULL_REQUEST_TEMPLATE.md is missing")
    else:
        text = pull_request.read_text(encoding="utf-8")
        for section in ("## Summary", "## Verification evidence", "## Checklist"):
            if section not in text:
                errors.append(f"EG-DEV-51: pull request template lacks {section}")
    return errors


def audience_document_errors(root: Path) -> list[str]:
    """Check the authoritative documents for agents, developers, and users.

    Args:
        root (Path): Repository root.

    Returns:
        list[str]: One error per missing audience document.
    """
    errors = [
        f"EG-DOC-20: {relative} is missing or empty"
        for relative in ("AGENTS.md", "CONTRIBUTING.md", "README.md")
        if not _nonempty_file(root, relative)
    ]
    adr_dir = root / "docs" / "adr"
    adr_documents = sorted(adr_dir.glob("*.md")) if adr_dir.is_dir() else []
    if not adr_documents or not any(
        path.read_text(encoding="utf-8").strip() for path in adr_documents
    ):
        errors.append("EG-DOC-20: docs/adr/ needs at least one non-empty ADR")
    return errors


def license_errors(root: Path) -> list[str]:
    """Check that the root LICENSE carries the full AGPL version 3 text.

    Args:
        root (Path): Repository root.

    Returns:
        list[str]: One error when the full license text is absent.
    """
    path = root / "LICENSE"
    if not path.is_file():
        return ["EG-LAW-10: root LICENSE is missing"]
    text = path.read_text(encoding="utf-8")
    if "GNU AFFERO GENERAL PUBLIC LICENSE" not in text or "Version 3" not in text:
        return ["EG-LAW-10: root LICENSE does not carry the full AGPL version 3 text"]
    return []


def security_errors(root: Path) -> list[str]:
    """Check that SECURITY.md names GitHub's confidential reporting channel.

    Args:
        root (Path): Repository root.

    Returns:
        list[str]: One error when confidential reporting is not documented.
    """
    path = root / "SECURITY.md"
    if not path.is_file():
        return ["EG-SEC-30: SECURITY.md is missing"]
    text = path.read_text(encoding="utf-8").lower()
    if "private vulnerability reporting" not in text or "security advisories" not in text:
        return ["EG-SEC-30: SECURITY.md must name GitHub private vulnerability reporting"]
    return []


CONTRACTS: dict[str, tuple[str, Callable[[Path], list[str]]]] = {
    "templates": ("DEV-51", template_errors),
    "audience-docs": ("DOC-20", audience_document_errors),
    "license": ("LAW-10", license_errors),
    "security": ("SEC-30", security_errors),
}


def main(argv: list[str] | None = None) -> int:
    """Run one named repository document contract.

    Args:
        argv (list[str] | None): Arguments without the executable name.

    Returns:
        int: 0 when conforming, 1 on findings, 2 on usage or read errors.
    """
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) != 1 or arguments[0] not in CONTRACTS:
        print(f"Usage: check_repository_contracts.py <{'|'.join(CONTRACTS)}>")
        return 2
    rule, check = CONTRACTS[arguments[0]]
    try:
        errors = check(REPO_ROOT)
    except OSError as error:
        print(f"ERROR: {rule}: cannot read repository contract: {error}")
        return 2
    for finding in errors:
        print(f"ERROR: {finding}")
    if errors:
        return 1
    print(f"Repository contract passed ({rule}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
