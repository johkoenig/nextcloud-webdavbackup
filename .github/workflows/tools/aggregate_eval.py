# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Aggregate needs-result evaluation for GitHub Actions workflows (EG-DEV-50).

Shared logic for the single aggregate job of each workflow. The aggregate
job receives the `needs` context as JSON and the event name, then decides
whether every required suite produced green evidence.

Rules:
  - On `pull_request`: every needed job must have result "success".
    A skipped, failed, or cancelled suite is never acceptable.
  - On `push` to main: "success" or "skipped" are acceptable, because
    pull-request-only jobs (e.g. branch-name, pr-reference) are
    legitimately skipped on push events.
  - "failure", "cancelled", and any unexpected result always fail.

Usage from a workflow step:
    python3 .github/workflows/tools/aggregate_eval.py "$NEEDS_JSON" "$EVENT_NAME"
"""

import json
import sys


def evaluate(needs: dict[str, dict[str, str]], event: str) -> tuple[bool, list[str]]:
    """Evaluate needs results against the event context.

    Args:
        needs (dict[str, dict[str, str]]): Needs context mapping each job ID
            to its result info.
        event (str): GitHub event name, for example "pull_request" or "push".

    Returns:
        tuple[bool, list[str]]: (ok, failures) where failures lists one
            "job=result" string per unacceptable suite result.
    """
    if event == "pull_request":
        allowed = {"success"}
    else:
        allowed = {"success", "skipped"}
    failures = [
        f"{job}={info.get('result', 'unknown')}"
        for job, info in needs.items()
        if info.get("result") not in allowed
    ]
    return (len(failures) == 0), failures


def main() -> int:
    """Evaluate the needs JSON from the command line and report the verdict.

    Returns:
        int: 0 when all suites are green, 1 on red suites, 2 on usage or
            JSON input errors.
    """
    if len(sys.argv) != 3:
        print("Usage: aggregate_eval.py <needs_json> <event_name>")
        return 2
    needs_json, event = sys.argv[1], sys.argv[2]
    try:
        needs = json.loads(needs_json)
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid needs JSON: {exc}")
        return 2
    ok, failures = evaluate(needs, event)
    if not ok:
        print("Not all suites green: " + ", ".join(failures))
        return 1
    print("All suites green")
    return 0


if __name__ == "__main__":
    sys.exit(main())
