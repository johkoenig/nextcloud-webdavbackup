# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Check that every workflow job sets an explicit `name:` attribute (EG-DEV-50).

Job names are the display labels shown on pull requests. A job without a
`name:` attribute shows its technical job ID instead, which is cryptic for
reviewers. This check parses .github/workflows/*.yml with a minimal
indentation-based scan (no YAML dependency) and fails if any job lacks a
job-level `name:` line.

Usage:
    python3 .github/workflows/tools/check_workflow_job_names.py
"""

import os
import re
import sys

WORKFLOWS_DIR = ".github/workflows"

# A job ID line: exactly two spaces of indentation, then the key.
JOB_ID_PATTERN = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$")
# A job-level `name:` line: exactly four spaces of indentation, no list dash.
JOB_NAME_PATTERN = re.compile(r"^    name:\s*\S")


def jobs_without_name(content: str) -> list[str]:
    """Return the IDs of all jobs in a workflow document that lack a `name:`."""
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


def main() -> int:
    if not os.path.isdir(WORKFLOWS_DIR):
        print(f"SKIP: {WORKFLOWS_DIR} not found.")
        return 0

    errors = 0
    for fname in sorted(os.listdir(WORKFLOWS_DIR)):
        if not fname.endswith((".yml", ".yaml")):
            continue
        path = os.path.join(WORKFLOWS_DIR, fname)
        with open(path, encoding="utf-8") as f:
            missing = jobs_without_name(f.read())
        for job_id in missing:
            print(f"ERROR: {fname}: job '{job_id}' has no explicit 'name:' attribute (EG-DEV-50).")
            errors += 1

    if errors > 0:
        print(f"\n{errors} job(s) without explicit name found. See EG-DEV-50.")
        return 1

    print("All workflow jobs set an explicit name (EG-DEV-50).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
