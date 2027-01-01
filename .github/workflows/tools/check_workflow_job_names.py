# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Check workflow job names and EG rule-code placement (EG-DEV-50).

Job names are the display labels shown on pull requests. A job without a
`name:` attribute shows its technical job ID instead, which is cryptic for
reviewers. This check parses .github/workflows/*.yml with a minimal
indentation-based scan (no YAML dependency) and fails if any job lacks a
job-level `name:` line.

Rule-coded job or step names are accepted only in the dedicated EG workflows.
Other workflows are coding-direct pipelines or non-blocking utilities and must
not present EG-rule checks under this repository's pipeline-ownership contract.

Usage:
    python3 .github/workflows/tools/check_workflow_job_names.py
"""

import os
import re
import sys

WORKFLOWS_DIR = ".github/workflows"
RULE_CODED_WORKFLOWS = frozenset(
    {"eg-pipeline.yml", "eg-pr-metadata.yml", "eg-issue-metadata.yaml"}
)

# A job ID line: exactly two spaces of indentation, then the key.
JOB_ID_PATTERN = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$")
# A job-level `name:` line: exactly four spaces of indentation, no list dash.
JOB_NAME_PATTERN = re.compile(r"^    name:\s*\S")
# Any job or step display-name line, including a step list dash.
NAME_LINE_PATTERN = re.compile(r"^\s*(?:-\s*)?name:\s*(.*?)\s*$")
# Short or fully qualified EG rule code, for example DEV-50 or EG-SEC-20.
RULE_CODE_PATTERN = re.compile(r"\b(?:EG-)?(?:DEV|DOC|COD|LAW|SEC)-\d+\b")


def jobs_without_name(content: str) -> list[str]:
    """Return the IDs of all jobs in a workflow document that lack a `name:`.

    Args:
        content (str): Workflow document content.

    Returns:
        list[str]: Job IDs without a job-level `name:` line, in document
            order.
    """
    without_name: list[str] = []
    in_jobs = False
    current_job: str | None = None
    current_has_name = False

    def close_job() -> None:
        nonlocal current_job, current_has_name
        if current_job is not None and not current_has_name:
            without_name.append(current_job)
        current_job = None
        current_has_name = False

    for line in content.splitlines():
        if not in_jobs:
            if re.match(r"^jobs:\s*$", line):
                in_jobs = True
            continue
        if line and not line.startswith(" ") and not line.startswith("#"):
            # Top-level key after the jobs section: section ends.
            close_job()
            break
        job_match = JOB_ID_PATTERN.match(line)
        if job_match:
            close_job()
            current_job = job_match.group(1)
            continue
        if current_job is not None and JOB_NAME_PATTERN.match(line):
            current_has_name = True
    close_job()
    return without_name


def rule_codes_in_names(content: str) -> list[str]:
    """Return EG rule codes used in job or step display names.

    Args:
        content (str): Workflow document content.

    Returns:
        list[str]: All rule codes found in `name:` lines, in document order.
    """
    codes: list[str] = []
    for line in content.splitlines():
        match = NAME_LINE_PATTERN.match(line)
        if match:
            codes.extend(RULE_CODE_PATTERN.findall(match.group(1)))
    return codes


def main() -> int:
    """Run the job-name and rule-code placement check over all workflows.

    Returns:
        int: 0 when every job has an explicit name and rule-coded checks
            stay in dedicated EG workflows or the workflows directory is
            missing, 1 on violations.
    """
    if not os.path.isdir(WORKFLOWS_DIR):
        print(f"SKIP: {WORKFLOWS_DIR} not found.")
        return 0

    errors = 0
    for fname in sorted(os.listdir(WORKFLOWS_DIR)):
        if not fname.endswith((".yml", ".yaml")):
            continue
        path = os.path.join(WORKFLOWS_DIR, fname)
        with open(path, encoding="utf-8") as f:
            content = f.read()
        missing = jobs_without_name(content)
        for job_id in missing:
            print(
                f"ERROR: {fname}: job '{job_id}' has no explicit 'name:' attribute (EG-DEV-50)."
            )
            errors += 1
        if fname not in RULE_CODED_WORKFLOWS:
            for code in rule_codes_in_names(content):
                print(
                    f"ERROR: {fname}: rule-coded check name '{code}' is outside the dedicated EG workflows "
                    "(pipeline ownership, EG-DEV-50)."
                )
                errors += 1

    if errors > 0:
        print(f"\n{errors} workflow job-name error(s) found. See EG-DEV-50.")
        return 1

    print(
        "All workflow jobs set an explicit name and rule-coded checks stay in dedicated EG workflows (EG-DEV-50)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
