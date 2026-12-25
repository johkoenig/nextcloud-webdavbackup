# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Refresh the pull request event payload after a delay on the opened action.

GitHub sends the pull_request payload as a snapshot taken when the event
fired. On the opened action, maintainers typically add type labels within the
first seconds after creation; the snapshot would not contain them, and the
metadata checks would fail on stale data. This helper waits for a configurable
delay and then re-fetches the current pull request through the GitHub API,
replacing the pull_request object in GITHUB_EVENT_PATH so downstream checks
evaluate current labels and body. On synchronize and reopened there is no
delay and no API call: the event payload is already current for code changes.

The helper fails closed: any configuration or API error exits non-zero so the
metadata checks never run against silently stale data.

Usage (GitHub Actions, pull_request events):
    GITHUB_TOKEN=... python3 .github/workflows/tools/pr_event_refresh.py

Environment:
    PR_REFRESH_DELAY_SECONDS  Optional delay before re-fetching (default 30);
                              applies only to the opened action.
"""

import json
import os
import sys
import time
import urllib.request
from typing import Any

DEFAULT_DELAY_SECONDS = 30.0


def api_get(path: str, token: str, repo: str) -> object | None:
    """Call the GitHub REST API GET endpoint; returns the parsed body.

    Args:
        path (str): API path appended to the repository URL, for example "/pulls/42".
        token (str): GitHub token used as the bearer credential.
        repo (str): Repository in "owner/name" form.

    Returns:
        object | None: Parsed JSON response body, or None when the response is empty.

    Raises:
        urllib.error.HTTPError: On non-2xx HTTP responses.
        urllib.error.URLError: On network-level failures.
    """
    url = f"https://api.github.com/repos/{repo}{path}"
    request = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(request) as response:
        body = response.read().decode()
    return json.loads(body) if body else None


def main() -> int:
    """Refresh GITHUB_EVENT_PATH with the current pull request state on opened.

    Returns:
        int: 0 on success or when the action is not opened (no-op),
            2 on configuration or API errors (fail closed).
    """
    token = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    event_path = os.environ.get("GITHUB_EVENT_PATH", "")
    if not token or not repo:
        print(
            "ERROR: GitHub token missing. Set GITHUB_TOKEN with 'pull-requests: read' permission "
            "(workflow permissions: pull-requests: read) and GITHUB_REPOSITORY in this project."
        )
        return 2
    if not event_path:
        print("ERROR: GITHUB_EVENT_PATH is not set; run this helper from a GitHub Actions pull_request event.")
        return 2
    delay_raw = os.environ.get("PR_REFRESH_DELAY_SECONDS", str(int(DEFAULT_DELAY_SECONDS)))
    try:
        delay = float(delay_raw)
    except ValueError:
        print(f"ERROR: PR_REFRESH_DELAY_SECONDS must be a number, got {delay_raw!r}.")
        return 2
    if delay < 0:
        print(f"ERROR: PR_REFRESH_DELAY_SECONDS must not be negative, got {delay_raw!r}.")
        return 2
    try:
        with open(event_path, encoding="utf-8") as event_file:
            event = json.load(event_file)
    except (OSError, json.JSONDecodeError) as event_error:
        print(f"ERROR: cannot read event payload: {type(event_error).__name__}: {event_error}")
        return 2
    if not isinstance(event, dict):
        print("ERROR: event payload is not a JSON object.")
        return 2
    action = event.get("action")
    if action != "opened":
        print(f"SKIP: action is {action!r}, not 'opened'; no delay and no API call needed.")
        return 0
    pull_request = event.get("pull_request")
    if not isinstance(pull_request, dict) or "number" not in pull_request:
        print("ERROR: event payload contains no pull request number on the opened action.")
        return 2
    number = pull_request["number"]
    if delay > 0:
        time.sleep(delay)
    # Re-fetch the current pull request state, not the event snapshot: the
    # payload reflects the moment the event fired, and labels added during the
    # delay window would otherwise be invisible to the metadata checks.
    try:
        fresh = api_get(f"/pulls/{number}", token, repo)
    except Exception as error:  # noqa: BLE001 - fail closed on any API error
        print(f"ERROR: could not re-fetch pull request #{number}: {type(error).__name__}: {error}")
        return 2
    if not isinstance(fresh, dict):
        print(f"ERROR: API returned a non-object payload for pull request #{number}.")
        return 2
    event["pull_request"] = fresh
    try:
        with open(event_path, "w", encoding="utf-8") as event_file:
            json.dump(event, event_file)
    except OSError as write_error:
        print(f"ERROR: cannot write refreshed event payload: {type(write_error).__name__}: {write_error}")
        return 2
    print(f"Refreshed event payload for pull request #{number} after {delay}s delay (opened action).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
