# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Tests for the issue triage bot (EG-DEV-31, #161, #166, #242)."""

import io
import json
import os
import time
import unittest
from contextlib import redirect_stdout
from typing import Any
from unittest.mock import mock_open, patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import issue_triage_bot


def make_issue(
    labels: list[str], native_type: str | None = None, number: int = 42
) -> dict[str, Any]:
    """Build a synthetic issue payload.

    Args:
        labels (list[str]): Names of the labels attached to the issue.
        native_type (str | None): Name of the native issue type, or None when unset.
        number (int): Issue number used in API paths.

    Returns:
        dict[str, Any]: Issue payload in the shape the GitHub API returns.
    """
    issue: dict[str, Any] = {
        "number": number,
        "labels": [{"name": name} for name in labels],
    }
    if native_type is not None:
        issue["type"] = {"name": native_type}
    return issue


def make_comment(comment_id: int, login: str, body: str) -> dict[str, Any]:
    """Build a synthetic issue comment payload.

    Args:
        comment_id (int): Comment identifier used in API paths.
        login (str): Login of the comment author.
        body (str): Comment body text.

    Returns:
        dict[str, Any]: Comment payload in the shape the GitHub API returns.
    """
    return {"id": comment_id, "user": {"login": login}, "body": body}


class AspectTests(unittest.TestCase):
    """Cover the independent aspect checks and the event-action routing (#242)."""

    def test_type_complete_requires_native_type(self) -> None:
        """Only a native type from the contract completes the type aspect."""
        self.assertTrue(issue_triage_bot.type_complete(make_issue([], "Bug")))
        self.assertFalse(issue_triage_bot.type_complete(make_issue(["bug"])))
        self.assertFalse(issue_triage_bot.type_complete(make_issue([], "Other")))

    def test_labels_complete_requires_content_label(self) -> None:
        """Only a label other than the triage markers completes the label aspect."""
        self.assertTrue(issue_triage_bot.labels_complete(make_issue(["bug"])))
        self.assertFalse(issue_triage_bot.labels_complete(make_issue([])))
        for marker in ("needs-type", "needs-label"):
            with self.subTest(marker=marker):
                self.assertFalse(issue_triage_bot.labels_complete(make_issue([marker])))

    def test_aspects_for_action_routes_independently(self) -> None:
        """The event action selects exactly the aspects to handle."""
        for action in ("typed", "untyped"):
            with self.subTest(action=action):
                self.assertEqual(("type",), issue_triage_bot.aspects_for_action(action))
        for action in ("labeled", "unlabeled"):
            with self.subTest(action=action):
                self.assertEqual(
                    ("labels",), issue_triage_bot.aspects_for_action(action)
                )
        both_actions: tuple[str | None, ...] = ("opened", "edited", None)
        for both_action in both_actions:
            with self.subTest(action=both_action):
                self.assertEqual(
                    ("type", "labels"), issue_triage_bot.aspects_for_action(both_action)
                )

    def test_plan_adds_each_incomplete_aspect_independently(self) -> None:
        """An issue missing both aspects gets both labels planned."""
        issue = make_issue([])
        self.assertEqual(
            {"type": "add", "labels": "add"},
            issue_triage_bot.plan(issue, ("type", "labels")),
        )

    def test_plan_handles_each_aspect_independently(self) -> None:
        """A complete type aspect is not touched while the label aspect is planned."""
        issue = make_issue([], "Bug")
        self.assertEqual(
            {"type": "none", "labels": "add"},
            issue_triage_bot.plan(issue, ("type", "labels")),
        )

    def test_plan_removes_marked_complete_aspect(self) -> None:
        """A complete and marked aspect is planned for removal."""
        issue = make_issue(["needs-type", "bug"], "Bug")
        self.assertEqual("remove", issue_triage_bot.plan_aspect(issue, "type"))

    def test_plan_keeps_marked_incomplete_aspect_unchanged(self) -> None:
        """Repeated events do not duplicate labels or comments."""
        issue = make_issue(["needs-type"])
        self.assertEqual("none", issue_triage_bot.plan_aspect(issue, "type"))


class MainTests(unittest.TestCase):
    """Exercise the entry point with a stale payload and a mocked API re-fetch."""

    def run_main(
        self,
        current_issue: dict[str, Any],
        payload_issue: dict[str, Any] | None = None,
        api_side_effect: Exception | None = None,
        env_extra: dict[str, str] | None = None,
        action: str = "opened",
        comments: list[dict[str, Any]] | None = None,
    ) -> tuple[int, str, list[tuple[str, str, Any]], list[float]]:
        """Run main() with an event snapshot and a mocked API re-fetch.

        The event payload may deliberately disagree with current_issue to prove
        the re-fetch wins.

        Args:
            current_issue (dict[str, Any]): Issue state returned by the mocked API re-fetch.
            payload_issue (dict[str, Any] | None): Issue snapshot inside the event
                payload, or None to reuse current_issue.
            api_side_effect (Exception | None): Exception raised by every mocked API
                call, or None for normal responses.
            env_extra (dict[str, str] | None): Extra environment variables for the run.
            action (str): GitHub event action stored in the event payload.
            comments (list[dict[str, Any]] | None): Comments returned by the mocked
                comment listing, or None for an empty list.

        Returns:
            tuple[int, str, list[tuple[str, str, Any]], list[float]]: (status, output,
                api_calls, sleeps) where api_calls holds (method, path, payload)
                tuples and sleeps holds the requested delay values.
        """
        payload_issue = payload_issue or current_issue
        event = json.dumps({"action": action, "issue": payload_issue})
        calls: list[tuple[str, str, Any]] = []
        sleeps: list[float] = []

        def fake_api(
            method: str,
            path: str,
            token: str,
            repo: str,
            payload: dict[str, Any] | None = None,
        ) -> object | None:
            calls.append((method, path, payload))
            if api_side_effect is not None:
                raise api_side_effect
            if method == "GET" and path == f"/issues/{current_issue['number']}":
                return current_issue
            if method == "GET" and path.startswith(
                f"/issues/{current_issue['number']}/comments"
            ):
                return comments if comments is not None else []
            return None

        env = {
            "GITHUB_TOKEN": "fake",
            "GITHUB_REPOSITORY": "owner/repo",
            "GITHUB_EVENT_PATH": "event.json",
        }
        if env_extra:
            env.update(env_extra)
        output = io.StringIO()
        with (
            patch.dict(os.environ, env),
            patch("builtins.open", mock_open(read_data=event)),
            patch.object(issue_triage_bot, "api", side_effect=fake_api),
            patch.object(
                time, "sleep", side_effect=lambda seconds: sleeps.append(seconds)
            ),
            redirect_stdout(output),
        ):
            status = issue_triage_bot.main()
        return status, output.getvalue(), calls, sleeps

    def test_missing_token_fails_with_permission_message(self) -> None:
        """A missing token is a configuration error and fails with guidance."""
        output = io.StringIO()
        with patch.dict(os.environ, {}, clear=True), redirect_stdout(output):
            status = issue_triage_bot.main()
        self.assertEqual(2, status)
        self.assertIn("issues: write", output.getvalue())

    def test_invalid_delay_fails_config(self) -> None:
        """A non-numeric delay is a configuration error."""
        status, output, _, _ = self.run_main(
            make_issue([]), env_extra={"TRIAGE_DELAY_SECONDS": "abc"}
        )
        self.assertEqual(2, status)
        self.assertIn("TRIAGE_DELAY_SECONDS", output)

    def test_negative_delay_fails_config(self) -> None:
        """A negative delay is a configuration error."""
        status, output, _, _ = self.run_main(
            make_issue([]), env_extra={"TRIAGE_DELAY_SECONDS": "-5"}
        )
        self.assertEqual(2, status)
        self.assertIn("TRIAGE_DELAY_SECONDS", output)

    def test_delay_sleeps_before_refetch_on_opened(self) -> None:
        """The configured delay is slept before the current state is fetched on opened."""
        status, _, calls, sleeps = self.run_main(
            make_issue(["bug"], "Bug"), env_extra={"TRIAGE_DELAY_SECONDS": "30"}
        )
        self.assertEqual(0, status)
        self.assertEqual([30.0], sleeps)
        self.assertEqual("GET", calls[0][0])

    def test_delay_applies_to_unlabeled_and_untyped(self) -> None:
        """Removal events keep the delay because metadata may be re-set immediately."""
        for action in ("unlabeled", "untyped"):
            with self.subTest(action=action):
                _, _, _, sleeps = self.run_main(
                    make_issue(["bug"], "Bug"),
                    env_extra={"TRIAGE_DELAY_SECONDS": "30"},
                    action=action,
                )
                self.assertEqual([30.0], sleeps)

    def test_delay_skips_for_current_state_events(self) -> None:
        """labeled, edited, and typed events are already current and skip the delay."""
        for action in ("labeled", "edited", "typed"):
            with self.subTest(action=action):
                _, _, calls, sleeps = self.run_main(
                    make_issue(["bug"], "Bug"),
                    env_extra={"TRIAGE_DELAY_SECONDS": "30"},
                    action=action,
                )
                self.assertEqual([], sleeps)
                self.assertEqual(["GET"], [call[0] for call in calls])

    def test_event_action_env_overrides_payload(self) -> None:
        """The EVENT_ACTION environment variable selects the aspects (#242)."""
        status, _, calls, _ = self.run_main(
            make_issue([]), action="opened", env_extra={"EVENT_ACTION": "typed"}
        )
        self.assertEqual(0, status)
        added = [
            call[2]["labels"][0] for call in calls if call[1] == "/issues/42/labels"
        ]
        self.assertEqual(["needs-type"], added)

    def test_add_flow_labels_both_aspects_and_comments(self) -> None:
        """An untriaged issue gets both triage labels and one comment per aspect."""
        status, output, calls, _ = self.run_main(make_issue([]))
        self.assertEqual(0, status)
        added = [
            call[2]["labels"][0] for call in calls if call[1] == "/issues/42/labels"
        ]
        self.assertEqual(["needs-type", "needs-label"], added)
        comment_bodies = [
            call[2]["body"] for call in calls if call[1] == "/issues/42/comments"
        ]
        self.assertEqual(2, len(comment_bodies))
        self.assertIn(issue_triage_bot.TYPE_MARKER, comment_bodies[0])
        self.assertIn(issue_triage_bot.LABEL_MARKER, comment_bodies[1])
        self.assertIn("needs-type", output)
        self.assertIn("needs-label", output)

    def test_add_flow_only_missing_aspect(self) -> None:
        """A complete type aspect suppresses the needs-type label."""
        status, _, calls, _ = self.run_main(make_issue([], "Bug"))
        self.assertEqual(0, status)
        added = [
            call[2]["labels"][0] for call in calls if call[1] == "/issues/42/labels"
        ]
        self.assertEqual(["needs-label"], added)

    def test_typed_event_handles_only_the_type_aspect(self) -> None:
        """A typed event adds needs-type but never touches the label aspect (#242)."""
        status, _, calls, _ = self.run_main(make_issue([]), action="typed")
        self.assertEqual(0, status)
        added = [
            call[2]["labels"][0] for call in calls if call[1] == "/issues/42/labels"
        ]
        self.assertEqual(["needs-type"], added)

    def test_labeled_event_handles_only_the_label_aspect(self) -> None:
        """A labeled event adds needs-label but never touches the type aspect (#242)."""
        status, _, calls, _ = self.run_main(make_issue([]), action="labeled")
        self.assertEqual(0, status)
        added = [
            call[2]["labels"][0] for call in calls if call[1] == "/issues/42/labels"
        ]
        self.assertEqual(["needs-label"], added)

    def test_remove_flow_deletes_label_and_rewrites_marked_comment(self) -> None:
        """A complete and marked aspect rewrites its comment before deleting the label (#166)."""
        comments = [
            make_comment(
                1,
                "github-actions[bot]",
                "guidance text\n" + issue_triage_bot.TYPE_MARKER,
            ),
            make_comment(2, "johkoenig", "a human comment"),
            make_comment(
                3, "github-actions[bot]", "historical guidance without marker"
            ),
        ]
        status, _, calls, _ = self.run_main(
            make_issue(["needs-type", "bug"], "Bug"), comments=comments
        )
        self.assertEqual(0, status)
        methods = [call[0] for call in calls]
        self.assertEqual(["GET", "GET", "PATCH", "DELETE"], methods)
        patch_call = next(call for call in calls if call[0] == "PATCH")
        self.assertEqual("/issues/comments/1", patch_call[1])
        self.assertEqual(
            issue_triage_bot.ASPECT_CONFIG["type"]["completion"], patch_call[2]["body"]
        )
        self.assertNotIn(issue_triage_bot.TYPE_MARKER, patch_call[2]["body"])
        self.assertEqual(("DELETE", "/issues/42/labels/needs-type", None), calls[-1])

    def test_remove_flow_ignores_comments_of_other_aspects(self) -> None:
        """A label-aspect removal never rewrites type-aspect comments (#242)."""
        comments = [
            make_comment(
                1,
                "github-actions[bot]",
                "type guidance\n" + issue_triage_bot.TYPE_MARKER,
            )
        ]
        status, _, calls, _ = self.run_main(
            make_issue(["needs-label", "bug"], "Bug"), comments=comments
        )
        self.assertEqual(0, status)
        self.assertNotIn("PATCH", [call[0] for call in calls])
        self.assertEqual(("DELETE", "/issues/42/labels/needs-label", None), calls[-1])

    def test_remove_flow_without_marked_comment_only_deletes_label(self) -> None:
        """A retry after a partial run finds no marked comment and only deletes the label (#166)."""
        status, _, calls, _ = self.run_main(
            make_issue(["needs-type", "bug"], "Bug"), comments=[]
        )
        self.assertEqual(0, status)
        self.assertNotIn("PATCH", [call[0] for call in calls])
        self.assertEqual("DELETE", calls[-1][0])

    def test_noop_flow_only_refetches(self) -> None:
        """A complete unmarked issue triggers only the state re-fetch."""
        status, output, calls, _ = self.run_main(make_issue(["bug"], "Bug"))
        self.assertEqual(0, status)
        self.assertEqual([("GET", "/issues/42", None)], calls)
        self.assertIn("nothing to do", output)

    def test_stale_payload_is_ignored(self) -> None:
        """An incomplete snapshot must not stamp a now-complete issue."""
        status, output, calls, _ = self.run_main(
            current_issue=make_issue(["bug"], "Bug"),
            payload_issue=make_issue([]),
        )
        self.assertEqual(0, status)
        self.assertEqual([("GET", "/issues/42", None)], calls)
        self.assertIn("nothing to do", output)

    def test_refetch_state_wins_for_add(self) -> None:
        """A complete snapshot must not suppress a now-incomplete issue."""
        status, _, calls, _ = self.run_main(
            current_issue=make_issue([]),
            payload_issue=make_issue(["bug"], "Bug"),
        )
        self.assertEqual(0, status)
        added = [
            call[2]["labels"][0] for call in calls if call[1] == "/issues/42/labels"
        ]
        self.assertEqual(["needs-type", "needs-label"], added)

    def test_api_error_never_fails_the_run(self) -> None:
        """API errors produce a warning but exit code 0 (no failure emails)."""
        status, output, _, _ = self.run_main(
            make_issue([]), api_side_effect=RuntimeError("boom")
        )
        self.assertEqual(0, status)
        self.assertIn("WARNING", output)


if __name__ == "__main__":
    unittest.main()
