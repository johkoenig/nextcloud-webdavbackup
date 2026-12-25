# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Triage assistant for issue metadata (EG-GIT-17).

GitHub cannot require native types or labels at issue creation, so a failing
metadata check only produces confusing failure emails. Instead this bot labels
untriaged issues with `needs-triage` and posts an explanatory comment, and
removes the label again once the metadata is complete. Triage never fails on
content or API errors (warnings only, no failure emails); a missing GitHub
token is a configuration error and fails fast with the required permission.

Usage (GitHub Actions, issues events):
    GITHUB_TOKEN=... python3 tools/issue_triage_bot.py

Environment:
    TRIAGE_DELAY_SECONDS  Optional delay before re-fetching the current issue
                          state (default 0); covers the window in which type
                          and labels are set right after issue creation.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

NATIVE_TYPES = frozenset({"Bug", "Feature", "Task"})
TYPE_LABELS = frozenset({"bug", "enhancement", "documentation", "question"})
TRIAGE_LABEL = "needs-triage"

COMMENT = (
    "Thanks for opening this issue! Per EG-GIT-17 every issue carries a native type "
    "(Bug, Feature, or Task) and at least one type label (bug, enhancement, "
    "documentation, question). Until a maintainer sets them, this issue carries the "
    "`needs-triage` label; it is removed automatically once the metadata is complete."
)


def label_names(issue: dict) -> set:
    """Return the label names of an issue payload."""
    labels = issue.get("labels")
    if not isinstance(labels, list):
        return set()
    return {entry.get("name") for entry in labels if isinstance(entry, dict)}


def metadata_complete(issue: dict) -> bool:
    """Check native type and at least one type label, without inferring either."""
    issue_type = issue.get("type")
    type_name = issue_type.get("name") if isinstance(issue_type, dict) else None
    return type_name in NATIVE_TYPES and bool(label_names(issue) & TYPE_LABELS)


def plan(issue: dict) -> tuple[str, bool]:
    """Return (label_action, post_comment) for an issue payload.

    label_action is "add", "remove", or "none"; post_comment is only true when
    the triage label is freshly added, so repeated events do not spam comments.
    """
    complete = metadata_complete(issue)
    marked = TRIAGE_LABEL in label_names(issue)
    if complete and marked:
        return ("remove", False)
    if not complete and not marked:
        return ("add", True)
    return ("none", False)


def api(method: str, path: str, token: str, repo: str, payload: dict | None = None) -> object | None:
    """Call the GitHub REST API; returns the parsed body and raises on HTTP errors."""
    url = f"https://api.github.com/repos/{repo}{path}"
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request) as response:
        body = response.read().decode()
    return json.loads(body) if body else None


def main() -> int:
    """Run triage against the current issue state after an optional delay.

    Configuration errors (missing token, event context, or invalid delay) fail
    fast with a clear message; triage itself never fails.
    """
    token = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    event_path = os.environ.get("GITHUB_EVENT_PATH", "")
    if not token or not repo:
        print(
            "ERROR: GitHub token missing. Set GITHUB_TOKEN with 'issues: write' permission "
            "(workflow permissions: issues: write) and GITHUB_REPOSITORY in this project."
        )
        return 2
    if not event_path:
        print("ERROR: GITHUB_EVENT_PATH is not set; run this bot from a GitHub Actions issues event.")
        return 2
    delay_raw = os.environ.get("TRIAGE_DELAY_SECONDS", "0")
    try:
        delay = float(delay_raw)
    except ValueError:
        print(f"ERROR: TRIAGE_DELAY_SECONDS must be a number, got {delay_raw!r}.")
        return 2
    if delay < 0:
        print(f"ERROR: TRIAGE_DELAY_SECONDS must not be negative, got {delay_raw!r}.")
        return 2
    try:
        with open(event_path, encoding="utf-8") as event_file:
            event = json.load(event_file)
        payload_issue = event.get("issue")
        if not isinstance(payload_issue, dict) or "number" not in payload_issue:
            print("SKIP: event payload contains no issue number.")
            return 0
        number = payload_issue["number"]
        if delay > 0:
            time.sleep(delay)
        issue = api("GET", f"/issues/{number}", token, repo)
        if not isinstance(issue, dict):
            print(f"WARNING: could not re-fetch issue #{number}; skipping triage.")
            return 0
        action, comment = plan(issue)
        if action == "none":
            print("Issue metadata triage: nothing to do.")
            return 0
        if action == "add":
            try:
                api(
                    "POST",
                    "/labels",
                    token,
                    repo,
                    {
                        "name": TRIAGE_LABEL,
                        "color": "fbca04",
                        "description": "Issue metadata (native type and type label) not set yet, EG-GIT-17",
                    },
                )
            except urllib.error.HTTPError as error:
                if error.code != 422:  # 422: label already exists
                    raise
            api("POST", f"/issues/{number}/labels", token, repo, {"labels": [TRIAGE_LABEL]})
            print(f"Added '{TRIAGE_LABEL}' to issue #{number}.")
        else:
            api("DELETE", f"/issues/{number}/labels/{TRIAGE_LABEL}", token, repo)
            print(f"Removed '{TRIAGE_LABEL}' from issue #{number}: metadata complete.")
        if comment:
            api("POST", f"/issues/{number}/comments", token, repo, {"body": COMMENT})
            print(f"Posted triage guidance comment on issue #{number}.")
        return 0
    except Exception as error:  # never fail the workflow: no failure emails, only warnings
        print(f"WARNING: triage bot could not complete: {type(error).__name__}: {error}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
