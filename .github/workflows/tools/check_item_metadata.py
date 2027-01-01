# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Validate item metadata from GitHub issue and pull request events (EG-DEV-31).

An item is either an issue or a pull request. Issues carry a native type
(Bug, Feature, or Task — GitHub-defined and not customizable) and at least one
label other than the triage markers. Pull requests have no native type and
carry at least one label other than the triage markers. Labels are arbitrary
and repo-defined: every label counts except the triage markers `needs-type`
and `needs-label`, which mark the respective metadata aspect as incomplete.
Labels are never inferred from the native type.

The native type check and the label check are independent validations: the
main function dispatches on the event action — `typed` and `untyped` events
validate only the native type, `labeled` and `unlabeled` events validate only
the labels, and `opened` and `edited` events validate both. Pull request
events validate only the labels because pull requests have no native type.

Pull request `opened` and `unlabeled` events are settled for
ITEM_SETTLE_DELAY_SECONDS and re-fetched through the GitHub API before
validation (see item_event.py); all other actions validate the event snapshot
without sleeping. API and configuration failures fail closed.

Usage (GitHub Actions, issue and pull_request events):
    python3 .github/workflows/tools/check_item_metadata.py
"""

import os
import sys
from typing import Any

import item_event

NATIVE_TYPES = frozenset({"Bug", "Feature", "Task"})
TYPE_TRIAGE_LABEL = "needs-type"
LABEL_TRIAGE_LABEL = "needs-label"
TRIAGE_LABELS = frozenset({TYPE_TRIAGE_LABEL, LABEL_TRIAGE_LABEL})
TYPE_ONLY_ACTIONS = frozenset({"typed", "untyped"})
LABEL_ONLY_ACTIONS = frozenset({"labeled", "unlabeled"})


def label_names(item: dict[str, Any]) -> set[str]:
    """Return the label names of an issue or pull request payload.

    Args:
        item (dict[str, Any]): GitHub issue or pull request payload.

    Returns:
        set[str]: Names of the labels attached to the item, empty when the
            payload carries no label list.
    """
    names: set[str] = set()
    labels = item.get("labels")
    if isinstance(labels, list):
        for entry in labels:
            if isinstance(entry, dict):
                name = entry.get("name")
                if isinstance(name, str):
                    names.add(name)
    return names


def validate_type(issue: dict[str, Any]) -> list[str]:
    """Check the native type of an issue without inferring it.

    Args:
        issue (dict[str, Any]): GitHub issue payload.

    Returns:
        list[str]: One error when the native type is missing or unknown, else empty.
    """
    issue_type = issue.get("type")
    type_name = issue_type.get("name") if isinstance(issue_type, dict) else None
    if type_name not in NATIVE_TYPES:
        return ["native issue type must be one of: Bug, Feature, Task"]
    return []


def validate_labels(item: dict[str, Any]) -> list[str]:
    """Check that at least one label other than the triage markers is attached.

    Args:
        item (dict[str, Any]): GitHub issue or pull request payload.

    Returns:
        list[str]: One error when no such label is present, else empty.
    """
    if not label_names(item) - TRIAGE_LABELS:
        return [
            f"at least one label other than the triage markers {sorted(TRIAGE_LABELS)} is required (EG-DEV-31)"
        ]
    return []


def main() -> int:
    """Validate the issue or pull request contained in the event payload.

    The event action selects the independent checks: `typed` and `untyped`
    validate only the native type, `labeled` and `unlabeled` validate only the
    labels, and every other issue action validates both. Pull request events
    validate only the labels.

    Returns:
        int: 0 when the metadata is valid, 1 on validation errors, 2 when the
            event cannot be read or settled (fail closed).
    """
    event_path = os.environ.get("GITHUB_EVENT_PATH", "")
    if not event_path:
        print("GITHUB_EVENT_PATH is required")
        return 2
    try:
        event = item_event.load_event(event_path)
    except RuntimeError as error:
        print(f"Unable to read metadata event: {error}")
        return 2
    action = event.get("action")
    if isinstance(event.get("issue"), dict):
        subject = "Issue"
        issue = event["issue"]
        if action in TYPE_ONLY_ACTIONS:
            errors = validate_type(issue)
        elif action in LABEL_ONLY_ACTIONS:
            errors = validate_labels(issue)
        else:
            errors = validate_type(issue) + validate_labels(issue)
    elif isinstance(event.get("pull_request"), dict):
        subject = "Pull request"
        try:
            item = item_event.current_pull_request(
                event,
                os.environ.get("GITHUB_TOKEN", ""),
                os.environ.get("GITHUB_REPOSITORY", ""),
                os.environ.get("ITEM_SETTLE_DELAY_SECONDS"),
            )
        except RuntimeError as error:
            print(f"Pull request metadata could not be settled (fail closed): {error}")
            return 2
        errors = validate_labels(item)
    else:
        print("Metadata event payload contains neither an issue nor a pull request")
        return 2
    for message in errors:
        print(f"{subject} metadata error: {message}")
    if errors:
        return 1
    print(f"{subject} metadata check passed (EG-DEV-31).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
