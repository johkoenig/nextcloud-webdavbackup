# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Enforce EG pipeline-rule ownership and aggregate membership (EG-DEV-50).

Every pipeline-enforcement rule from EG 3.0.0 has exactly one owning job.
DEV-50 has the two reference-mandated full and metadata aggregates. DEV-31 has
one blocking pull request metadata job and one non-blocking issue triage job.
No other sharing is accepted. Every multi-job workflow must also include all
other jobs in its single aggregate job's `needs` list.

Usage:
    python3 .github/workflows/tools/check_pipeline_ownership.py
"""

import re
import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS = (
    ".github/workflows/eg-pipeline.yml",
    ".github/workflows/eg-pr-metadata.yml",
    ".github/workflows/eg-issue-metadata.yaml",
)
Owner = tuple[str, str]
RULE_OWNERS: dict[str, tuple[Owner, ...]] = {
    "COD-10": ((".github/workflows/eg-pipeline.yml", "layer-structure"),),
    "COD-11": ((".github/workflows/eg-pipeline.yml", "repository-layout"),),
    "COD-20": ((".github/workflows/eg-pipeline.yml", "strict-typing"),),
    "COD-21": ((".github/workflows/eg-pipeline.yml", "pinned-installs"),),
    "COD-31": ((".github/workflows/eg-pipeline.yml", "return-types"),),
    "COD-40": ((".github/workflows/eg-pipeline.yml", "exception-handling"),),
    "COD-51": ((".github/workflows/eg-pipeline.yml", "coverage"),),
    "COD-52": ((".github/workflows/eg-pipeline.yml", "test-assertions"),),
    "COD-60": ((".github/workflows/eg-pipeline.yml", "docstrings"),),
    "DEV-10": ((".github/workflows/eg-pipeline.yml", "commit-messages"),),
    "DEV-11": ((".github/workflows/eg-pipeline.yml", "project-version"),),
    "DEV-12": ((".github/workflows/eg-pipeline.yml", "version-history"),),
    "DEV-21": ((".github/workflows/eg-pipeline.yml", "branch-name"),),
    "DEV-23": ((".github/workflows/eg-pipeline.yml", "branch-updated"),),
    "DEV-24": ((".github/workflows/eg-pipeline.yml", "eg-config"),),
    "DEV-30": ((".github/workflows/eg-pr-metadata.yml", "pr-issue-ref"),),
    "DEV-31": (
        (".github/workflows/eg-pr-metadata.yml", "pr-metadata"),
        (".github/workflows/eg-issue-metadata.yaml", "triage"),
    ),
    "DEV-40": ((".github/workflows/eg-pipeline.yml", "ai-attribution"),),
    "DEV-50": (
        (".github/workflows/eg-pipeline.yml", "eg"),
        (".github/workflows/eg-pr-metadata.yml", "metadata"),
    ),
    "DEV-51": ((".github/workflows/eg-pipeline.yml", "repository-templates"),),
    "DOC-11": ((".github/workflows/eg-pipeline.yml", "doc-language"),),
    "DOC-20": ((".github/workflows/eg-pipeline.yml", "audience-docs"),),
    "DOC-30": ((".github/workflows/eg-pipeline.yml", "markdownlint"),),
    "DOC-31": ((".github/workflows/eg-pipeline.yml", "table-compaction"),),
    "DOC-32": ((".github/workflows/eg-pipeline.yml", "doc-links"),),
    "DOC-41": ((".github/workflows/eg-pipeline.yml", "changelog"),),
    "LAW-10": ((".github/workflows/eg-pipeline.yml", "license"),),
    "LAW-11": ((".github/workflows/eg-pipeline.yml", "spdx-headers"),),
    "LAW-20": ((".github/workflows/eg-pipeline.yml", "authors"),),
    "LAW-21": ((".github/workflows/eg-pipeline.yml", "third-party-licenses"),),
    "SEC-10": ((".github/workflows/eg-pipeline.yml", "secrets-scan"),),
    "SEC-11": ((".github/workflows/eg-pipeline.yml", "pii-scan"),),
    "SEC-12": ((".github/workflows/eg-pipeline.yml", "authorship-scan"),),
    "SEC-20": ((".github/workflows/eg-pipeline.yml", "semgrep"),),
    "SEC-21": ((".github/workflows/eg-pipeline.yml", "action-pins"),),
    "SEC-22": ((".github/workflows/eg-pipeline.yml", "workflow-permissions"),),
    "SEC-30": ((".github/workflows/eg-pipeline.yml", "security-policy"),),
    "SEC-31": ((".github/workflows/eg-pipeline.yml", "dependabot"),),
    "SEC-32": ((".github/workflows/eg-pipeline.yml", "dependency-audit"),),
}
RULE_ID = re.compile(r"\b(?:EG-)?([A-Z]{3}-\d{2})\b")


def ownership_errors(documents: dict[str, Any]) -> list[str]:
    """Compare actual workflow job ownership with the EG 3.0 contract.

    Args:
        documents (dict[str, Any]): Workflow filename to parsed YAML mapping.

    Returns:
        list[str]: One error per missing, unexpected, duplicate, or misnamed owner.
    """
    actual: dict[str, list[Owner]] = {}
    errors: list[str] = []
    for filename, document in documents.items():
        jobs = document.get("jobs") if isinstance(document, dict) else None
        if not isinstance(jobs, dict):
            errors.append(f"{filename}: jobs must be a mapping")
            continue
        for job_id, job in jobs.items():
            name = job.get("name", "") if isinstance(job, dict) else ""
            rule_ids = RULE_ID.findall(str(name))
            if not rule_ids:
                errors.append(f"{filename}:{job_id}: job name has no EG rule ID")
            for rule in rule_ids:
                actual.setdefault(rule, []).append((filename, str(job_id)))
    for rule in sorted(set(RULE_OWNERS) - set(actual)):
        errors.append(f"{rule}: owning pipeline job is missing")
    for rule in sorted(set(actual) - set(RULE_OWNERS)):
        errors.append(f"{rule}: unexpected pipeline rule ID in job names")
    for rule, expected in RULE_OWNERS.items():
        found = tuple(sorted(actual.get(rule, [])))
        wanted = tuple(sorted(expected))
        if found != wanted:
            errors.append(f"{rule}: expected owners {wanted}, found {found}")
    return errors


def load_documents(root: Path) -> dict[str, Any]:
    """Load the three EG workflow documents.

    Args:
        root (Path): Repository root.

    Returns:
        dict[str, Any]: Workflow filename to parsed YAML document.

    Raises:
        RuntimeError: When a workflow is missing, malformed, or not a mapping.
    """
    documents: dict[str, Any] = {}
    for relative in WORKFLOWS:
        try:
            document = yaml.safe_load((root / relative).read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as error:
            raise RuntimeError(f"cannot load {relative}: {error}") from error
        if not isinstance(document, dict):
            raise RuntimeError(f"{relative}: workflow must be a mapping")
        documents[relative] = document
    return documents


def load_aggregate_documents(root: Path) -> dict[str, Any]:
    """Load every workflow document for aggregate membership validation.

    Args:
        root (Path): Repository root.

    Returns:
        dict[str, Any]: Workflow relative path to parsed YAML document.

    Raises:
        RuntimeError: When workflows are missing, malformed, or not mappings.
    """
    documents: dict[str, Any] = {}
    workflow_dir = root / ".github/workflows"
    paths = sorted([*workflow_dir.glob("*.yml"), *workflow_dir.glob("*.yaml")])
    if not paths:
        raise RuntimeError("no workflow documents found")
    for path in paths:
        relative = path.relative_to(root).as_posix()
        try:
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as error:
            raise RuntimeError(f"cannot load {relative}: {error}") from error
        if not isinstance(document, dict):
            raise RuntimeError(f"{relative}: workflow must be a mapping")
        documents[relative] = document
    return documents


def aggregate_membership_errors(documents: dict[str, Any]) -> list[str]:
    """Validate that every multi-job workflow has one complete aggregate.

    Args:
        documents (dict[str, Any]): Workflow filename to parsed YAML mapping.

    Returns:
        list[str]: One error per missing, unknown, or invalid aggregate relationship.
    """
    errors: list[str] = []
    for filename, document in documents.items():
        jobs = document.get("jobs")
        if not isinstance(jobs, dict):
            errors.append(f"{filename}: jobs must be a mapping")
            continue
        if len(jobs) <= 1:
            continue
        if any(not isinstance(job, dict) for job in jobs.values()):
            errors.append(f"{filename}: every job must be a mapping")
            continue
        aggregates = [
            (str(job_id), job)
            for job_id, job in jobs.items()
            if job.get("if") == "always()"
        ]
        if len(aggregates) != 1:
            errors.append(
                f"{filename}: expected exactly one aggregate job with 'if: always()', found {len(aggregates)}"
            )
            continue
        aggregate_id, aggregate = aggregates[0]
        all_ids = {str(job_id) for job_id in jobs}
        raw_needs = aggregate.get("needs", [])
        if isinstance(raw_needs, str):
            needs = {raw_needs}
        elif isinstance(raw_needs, list):
            needs = {str(job_id) for job_id in raw_needs}
        else:
            errors.append(f"{filename}: aggregate job '{aggregate_id}' needs must be a list or string")
            continue
        missing = (all_ids - {aggregate_id}) - needs
        if missing:
            errors.append(
                f"{filename}: aggregate job '{aggregate_id}' needs list is missing jobs: "
                f"{', '.join(sorted(missing))}"
            )
        unknown = needs - all_ids
        if unknown:
            errors.append(
                f"{filename}: aggregate job '{aggregate_id}' needs unknown jobs: "
                f"{', '.join(sorted(unknown))}"
            )
        if aggregate_id in needs:
            errors.append(f"{filename}: aggregate job '{aggregate_id}' must not list itself in needs")
    return errors


def main() -> int:
    """Run the complete pipeline ownership and aggregate contract.

    Returns:
        int: 0 when ownership and aggregate membership are valid, 1 on findings, 2 on load errors.
    """
    try:
        errors = ownership_errors(load_documents(REPO_ROOT))
        errors.extend(aggregate_membership_errors(load_aggregate_documents(REPO_ROOT)))
    except RuntimeError as error:
        print(f"ERROR: {error}")
        return 2
    for finding in errors:
        print(f"ERROR: {finding}")
    if errors:
        return 1
    print(f"All {len(RULE_OWNERS)} pipeline rules and all workflow aggregates satisfy EG-DEV-50.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
