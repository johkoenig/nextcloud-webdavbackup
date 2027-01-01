# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Triage assistant for issue metadata (EG-DEV-31, #161, #166, #242).

GitHub cannot require native types or labels at issue creation, so a failing
metadata check only produces confusing failure emails. Instead this bot labels
untriaged issues with `needs-type` and `needs-label` and posts an explanatory
comment per aspect, and removes each label again once its aspect is complete.
The native type check (Bug, Feature, or Task — GitHub-defined and not
customizable) and the label check (at least one label other than the triage
markers) are independent validations: the bot manages `needs-type` and
`needs-label` independently and only for the aspects selected by the event
action — `typed` and `untyped` events handle the type aspect, `labeled` and
`unlabeled` events handle the label aspect, and every other event handles
both. Labels are arbitrary and every label counts except the triage markers.
Triage never fails on content or API errors (warnings only, no failure
emails); a missing GitHub token is a configuration error and fails fast with
the required permission.

Each aspect carries its own invisible marker in the guidance comment; only
marked comments are rewritten into the aspect's completion notice when the
label is removed, so historical comments stay untouched (no migration). The
marker is removed from the rewritten body, and the comment is rewritten before
the label is deleted, which makes a cancelled run safe to retry.

Usage (GitHub Actions, issues events):
    GITHUB_TOKEN=... python3 .github/workflows/tools/issue_triage_bot.py

Environment:
    TRIAGE_DELAY_SECONDS  Optional delay before re-fetching the current issue
                          state (default 0); applies only to `opened`,
                          `unlabeled`, and `untyped` events, which can be
                          followed by an immediate metadata change.
    EVENT_ACTION          Optional event action override; defaults to the
                          action in the event payload.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

NATIVE_TYPES = frozenset({"Bug", "Feature", "Task"})
TYPE_LABEL = "needs-type"
LABEL_LABEL = "needs-label"
DELAY_ACTIONS = frozenset({"opened", "unlabeled", "untyped"})
TYPE_ONLY_ACTIONS = frozenset({"typed", "untyped"})
LABEL_ONLY_ACTIONS = frozenset({"labeled", "unlabeled"})
API_TIMEOUT_SECONDS = 30
BOT_LOGIN = "github-actions[bot]"
TYPE_MARKER = "<!-- eg-dev-31-type -->"
LABEL_MARKER = "<!-- eg-dev-31-label -->"

TYPE_COMMENT = (
    "Thanks for opening this issue! Per EG-DEV-31 every issue carries a native type "
    "(Bug, Feature, or Task). Until a maintainer sets it, this issue carries the `needs-type` "
    "label; it is removed automatically once the native type is set.\n\n" + TYPE_MARKER
)
LABEL_COMMENT = (
    "Thanks for opening this issue! Per EG-DEV-31 every issue carries at least one label other "
    "than the triage markers. Until a maintainer sets one, this issue carries the `needs-label` "
    "label; it is removed automatically once a label is set.\n\n" + LABEL_MARKER
)
TYPE_COMPLETION_COMMENT = (
    "Native type set - `needs-type` has been removed automatically. (EG-DEV-31)"
)
LABEL_COMPLETION_COMMENT = (
    "Label set - `needs-label` has been removed automatically. (EG-DEV-31)"
)

ASPECT_CONFIG: dict[str, dict[str, Any]] = {
    "type": {
        "label": TYPE_LABEL,
        "marker": TYPE_MARKER,
        "comment": TYPE_COMMENT,
        "completion": TYPE_COMPLETION_COMMENT,
        "description": "Native issue type (Bug, Feature, or Task) not set yet, EG-DEV-31",
        "complete": None,  # bound below after the function definitions
    },
    "labels": {
        "label": LABEL_LABEL,
        "marker": LABEL_MARKER,
        "comment": LABEL_COMMENT,
        "completion": LABEL_COMPLETION_COMMENT,
        "description": "At least one content label not set yet, EG-DEV-31",
        "complete": None,  # bound below after the function definitions
    },
}


def label_names(issue: dict[str, Any]) -> set[str]:
    """Return the label names of an issue payload.

    Args:
        issue (dict[str, Any]): GitHub issue payload as parsed from JSON.

    Returns:
        set[str]: Names of the labels attached to the issue, empty when the
            payload carries no label list.
    """
    names: set[str] = set()
    labels = issue.get("labels")
    if isinstance(labels, list):
        for entry in labels:
            if isinstance(entry, dict):
                name = entry.get("name")
                if isinstance(name, str):
                    names.add(name)
    return names


def type_complete(issue: dict[str, Any]) -> bool:
    """Check that the issue carries a native type from NATIVE_TYPES.

    Args:
        issue (dict[str, Any]): GitHub issue payload as parsed from JSON.

    Returns:
        bool: True when the issue carries a native type (Bug, Feature, or Task).
    """
    issue_type = issue.get("type")
    type_name = issue_type.get("name") if isinstance(issue_type, dict) else None
    return type_name in NATIVE_TYPES


def labels_complete(issue: dict[str, Any]) -> bool:
    """Check that the issue carries at least one label other than the triage markers.

    Args:
        issue (dict[str, Any]): GitHub issue payload as parsed from JSON.

    Returns:
        bool: True when at least one label other than `needs-type` and `needs-label` is attached.
    """
    triage_labels = {TYPE_LABEL, LABEL_LABEL}
    return bool(label_names(issue) - triage_labels)


ASPECT_CONFIG["type"]["complete"] = type_complete
ASPECT_CONFIG["labels"]["complete"] = labels_complete


def aspects_for_action(action: str | None) -> tuple[str, ...]:
    """Return the metadata aspects selected by the event action.

    Args:
        action (str | None): GitHub event action, or None when unknown.

    Returns:
        tuple[str, ...]: ("type",) for `typed` and `untyped`, ("labels",) for `labeled`
            and `unlabeled`, and ("type", "labels") for every other action.
    """
    if action in TYPE_ONLY_ACTIONS:
        return ("type",)
    if action in LABEL_ONLY_ACTIONS:
        return ("labels",)
    return ("type", "labels")


def plan_aspect(issue: dict[str, Any], aspect: str) -> str:
    """Return the label action for one metadata aspect of an issue payload.

    Args:
        issue (dict[str, Any]): GitHub issue payload as parsed from JSON.
        aspect (str): Metadata aspect, "type" or "labels".

    Returns:
        str: "add" when the aspect is incomplete and unmarked, "remove" when the
            aspect is complete and marked, else "none".
    """
    config = ASPECT_CONFIG[aspect]
    complete: Callable[[dict[str, Any]], bool] = config["complete"]
    triage_label: str = config["label"]
    if complete(issue):
        return "remove" if triage_label in label_names(issue) else "none"
    return "add" if triage_label not in label_names(issue) else "none"


def plan(issue: dict[str, Any], aspects: tuple[str, ...]) -> dict[str, str]:
    """Return the label actions for the selected metadata aspects.

    Args:
        issue (dict[str, Any]): GitHub issue payload as parsed from JSON.
        aspects (tuple[str, ...]): Aspects to plan, from aspects_for_action.

    Returns:
        dict[str, str]: Maps each aspect to its label action ("add", "remove", or "none").
    """
    return {aspect: plan_aspect(issue, aspect) for aspect in aspects}


def api(
    method: str, path: str, token: str, repo: str, payload: dict[str, Any] | None = None
) -> object | None:
    """Call the GitHub REST API; returns the parsed body and raises on HTTP errors.

    Args:
        method (str): HTTP method, for example "GET" or "POST".
        path (str): API path appended to the repository URL, for example "/issues/42".
        token (str): GitHub token used as the bearer credential.
        repo (str): Repository in "owner/name" form.
        payload (dict[str, Any] | None): JSON body to send, or None for no body.

    Returns:
        object | None: Parsed JSON response body, or None when the response is empty.
    """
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
    with urllib.request.urlopen(request, timeout=API_TIMEOUT_SECONDS) as response:
        body = response.read().decode()
    return json.loads(body) if body else None


def rewrite_completion_comments(
    number: int, token: str, repo: str, aspect: str
) -> None:
    """Rewrite marked guidance comments of one aspect into its completion notice.

    Lists the issue comments and updates each comment written by this bot that
    still carries the aspect's triage marker. The marker is removed from the
    rewritten body so a comment is never rewritten twice. Comments without the
    marker (including all historical posts) stay untouched. Failures are
    warnings only, following the never-fail design of the triage bot.

    Args:
        number (int): Issue number whose comments are rewritten.
        token (str): GitHub token used as the bearer credential.
        repo (str): Repository in "owner/name" form.
        aspect (str): Metadata aspect, "type" or "labels".
    """
    config = ASPECT_CONFIG[aspect]
    marker: str = config["marker"]
    completion: str = config["completion"]
    try:
        comments = api("GET", f"/issues/{number}/comments?per_page=100", token, repo)
        if not isinstance(comments, list):
            return
        for entry in comments:
            if not isinstance(entry, dict):
                continue
            user = entry.get("user")
            login = user.get("login") if isinstance(user, dict) else None
            body = entry.get("body")
            comment_id = entry.get("id")
            if (
                login == BOT_LOGIN
                and isinstance(body, str)
                and marker in body
                and isinstance(comment_id, int)
            ):
                api(
                    "PATCH",
                    f"/issues/comments/{comment_id}",
                    token,
                    repo,
                    {"body": completion},
                )
                print(
                    f"Rewrote guidance comment {comment_id} on issue #{number}: {aspect} aspect complete."
                )
    except Exception as error:  # noqa: BLE001 - trust boundary: report and never fail the workflow
        print(
            f"WARNING: could not rewrite guidance comment on issue #{number}: {type(error).__name__}: {error}"
        )


def ensure_label(token: str, repo: str, label: str, description: str) -> None:
    """Create a triage label when it does not exist yet.

    Args:
        token (str): GitHub token used as the bearer credential.
        repo (str): Repository in "owner/name" form.
        label (str): Label name to create.
        description (str): Label description.

    Raises:
        urllib.error.HTTPError: Re-raised when creation fails with a status other
            than 422 (label already exists).
    """
    try:
        api(
            "POST",
            "/labels",
            token,
            repo,
            {"name": label, "color": "fbca04", "description": description},
        )
    except urllib.error.HTTPError as error:
        if error.code != 422:  # 422: label already exists
            raise


def main() -> int:
    """Run the triage bot against the current issues event payload.

    Configuration errors (missing token or event context) fail fast with a
    clear message naming the required permission; triage itself never fails.

    Returns:
        int: 0 for triage outcomes and warnings, 2 on configuration errors.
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
        print(
            "ERROR: GITHUB_EVENT_PATH is not set; run this bot from a GitHub Actions issues event."
        )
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
        # The settling delay covers only events that can be followed by an
        # immediate metadata change; label/type additions are already current
        # when their event fires and need no wait.
        action = os.environ.get("EVENT_ACTION") or event.get("action")
        if delay > 0 and action in DELAY_ACTIONS:
            time.sleep(delay)
        # Decide on the current issue state, not on the event snapshot: the
        # payload reflects the moment the event fired, and delayed runs could
        # otherwise stamp triage labels on issues whose metadata was set meanwhile.
        issue = api("GET", f"/issues/{number}", token, repo)
        if not isinstance(issue, dict):
            print(f"WARNING: could not re-fetch issue #{number}; skipping triage.")
            return 0
        aspects = aspects_for_action(action)
        plans = plan(issue, aspects)
        if not any(label_action != "none" for label_action in plans.values()):
            print("Issue metadata triage: nothing to do.")
            return 0
        for aspect, label_action in plans.items():
            if label_action == "none":
                continue
            config = ASPECT_CONFIG[aspect]
            triage_label: str = config["label"]
            if label_action == "add":
                ensure_label(token, repo, triage_label, config["description"])
                api(
                    "POST",
                    f"/issues/{number}/labels",
                    token,
                    repo,
                    {"labels": [triage_label]},
                )
                print(f"Added '{triage_label}' to issue #{number}.")
                api(
                    "POST",
                    f"/issues/{number}/comments",
                    token,
                    repo,
                    {"body": config["comment"]},
                )
                print(f"Posted {aspect} triage guidance comment on issue #{number}.")
            else:
                # Idempotent order (#166): rewrite the marked comment first, then
                # delete the label, so a cancelled run can be retried safely.
                rewrite_completion_comments(number, token, repo, aspect)
                api("DELETE", f"/issues/{number}/labels/{triage_label}", token, repo)
                print(
                    f"Removed '{triage_label}' from issue #{number}: {aspect} aspect complete."
                )
        return 0
    except Exception as error:  # noqa: BLE001 - trust boundary: report and never fail the workflow
        print(
            f"WARNING: triage bot could not complete: {type(error).__name__}: {error}"
        )
        return 0


if __name__ == "__main__":
    sys.exit(main())
