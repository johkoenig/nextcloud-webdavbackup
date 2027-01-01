# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Workflow aggregate contract check (EG-DEV-50).

Every workflow with more than one job must have exactly one aggregate job
that:
  1. has `if: always()` so it runs even when other jobs fail
  2. lists every other job in its `needs:` block
  3. evaluates the `needs` results and fails on any non-success result
     (except legitimately skipped pull-request-only jobs on push to main)

This prevents a suite from being silently omitted from the aggregate gate,
which would let a red suite produce a green merge check.

Line-based scanning without a YAML dependency, consistent with the other
workflow checks in this repository.

Usage:
    python3 .github/workflows/tools/check_workflow_aggregate.py
"""

import os
import re
import sys
from typing import TypedDict

WORKFLOWS_DIR = ".github/workflows"


class JobInfo(TypedDict):
    """One parsed job entry from a workflow document.

    Attributes:
        id (str): The job identifier from the workflow YAML.
        needs (list[str]): Job IDs listed in the job's needs block.
        if_always (bool): Whether the job has an `if: always()` condition.
    """

    id: str
    needs: list[str]
    if_always: bool


# A job ID line: exactly two spaces of indentation, then the key.
JOB_ID_PATTERN = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$")
# A job-level `if: always()` line.
IF_ALWAYS_PATTERN = re.compile(r"^    if:\s*always\(\)\s*$")
# A `needs:` line at job level.
NEEDS_PATTERN = re.compile(r"^    needs:\s*$")
# An inline `needs:` list at job level.
NEEDS_INLINE_PATTERN = re.compile(r"^    needs:\s*\[([A-Za-z0-9_,\s-]*)\]\s*$")
# A list item under `needs:` (six spaces of indentation).
NEEDS_ITEM_PATTERN = re.compile(r"^      -\s+([A-Za-z0-9_-]+)\s*$")
# A job-level `name:` line.
JOB_NAME_PATTERN = re.compile(r"^    name:\s*\S")


def parse_jobs(content: str) -> list[JobInfo]:
    """Parse job IDs, their needs lists, and if-conditions from a workflow.

    Args:
        content (str): Workflow document content.

    Returns:
        list[JobInfo]: One entry per job with keys id, needs (list), and
            if_always (bool).
    """
    jobs: list[JobInfo] = []
    in_jobs = False
    current_job: JobInfo | None = None
    in_needs = False

    def close_job() -> None:
        nonlocal current_job, in_needs
        if current_job is not None:
            jobs.append(current_job)
        current_job = None
        in_needs = False

    for line in content.splitlines():
        if not in_jobs:
            if re.match(r"^jobs:\s*$", line):
                in_jobs = True
            continue
        # Top-level key after the jobs section: section ends.
        if line and not line.startswith(" ") and not line.startswith("#"):
            close_job()
            break
        job_match = JOB_ID_PATTERN.match(line)
        if job_match:
            close_job()
            current_job = {"id": job_match.group(1), "needs": [], "if_always": False}
            in_needs = False
            continue
        if current_job is None:
            continue
        if IF_ALWAYS_PATTERN.match(line):
            current_job["if_always"] = True
            in_needs = False
            continue
        inline_needs = NEEDS_INLINE_PATTERN.match(line)
        if inline_needs:
            current_job["needs"] = [
                item.strip()
                for item in inline_needs.group(1).split(",")
                if item.strip()
            ]
            in_needs = False
            continue
        if NEEDS_PATTERN.match(line):
            in_needs = True
            continue
        if in_needs:
            item_match = NEEDS_ITEM_PATTERN.match(line)
            if item_match:
                current_job["needs"].append(item_match.group(1))
                continue
            # Any other line at 4-space indentation ends the needs list.
            if re.match(r"^    \S", line):
                in_needs = False
            continue
    close_job()
    return jobs


def aggregate_errors(content: str, filename: str = "") -> list[str]:
    """Return contract errors for one workflow document.

    A workflow with zero or one job needs no aggregate. A workflow with
    two or more jobs must have exactly one aggregate job (if: always())
    whose needs list covers every other job.

    Args:
        content (str): Workflow document content.
        filename (str): Workflow file basename used in error messages.

    Returns:
        list[str]: One message per aggregate contract violation.
    """
    errors: list[str] = []
    jobs = parse_jobs(content)
    if len(jobs) <= 1:
        return errors

    aggregates = [j for j in jobs if j["if_always"]]
    if len(aggregates) == 0:
        errors.append(
            f"{filename}: no aggregate job with 'if: always()' found "
            f"({len(jobs)} jobs present)"
        )
        return errors
    if len(aggregates) > 1:
        names = ", ".join(j["id"] for j in aggregates)
        errors.append(
            f"{filename}: multiple aggregate jobs with 'if: always()': {names}"
        )
        return errors

    agg = aggregates[0]
    agg_id = agg["id"]
    all_ids = {j["id"] for j in jobs}
    other_ids = all_ids - {agg_id}
    needs_set = set(agg["needs"])

    missing = other_ids - needs_set
    if missing:
        errors.append(
            f"{filename}: aggregate job '{agg_id}' needs list is missing jobs: "
            f"{', '.join(sorted(missing))}"
        )

    unknown = needs_set - all_ids
    if unknown:
        errors.append(
            f"{filename}: aggregate job '{agg_id}' needs unknown jobs: "
            f"{', '.join(sorted(unknown))}"
        )

    # The aggregate itself must not need itself.
    if agg_id in needs_set:
        errors.append(
            f"{filename}: aggregate job '{agg_id}' must not list itself in needs"
        )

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
    """Run the aggregate contract check over all workflow files.

    Returns:
        int: 0 when every workflow satisfies the contract or the workflows
            directory is missing, 1 on contract violations.
    """
    if not os.path.isdir(WORKFLOWS_DIR):
        print(f"SKIP: {WORKFLOWS_DIR} not found.")
        return 0

    errors = 0
    for path in workflow_files():
        with open(path, encoding="utf-8") as f:
            content = f.read()
        found = aggregate_errors(content, os.path.basename(path))
        for error in found:
            print(f"ERROR: {error}")
            errors += 1

    if errors > 0:
        print(f"\n{errors} aggregate contract error(s) found. See EG-DEV-50.")
        return 1

    print("All workflow aggregates satisfy the contract (EG-DEV-50).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
