# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Tests for the issue triage bot (EG-GIT-17)."""

import io
import json
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, mock_open, patch

import issue_triage_bot


def make_issue(labels: list[str], native_type: str | None = None) -> dict:
    """Build a synthetic issue payload."""
    issue: dict = {"number": 42, "labels": [{"name": name} for name in labels]}
    if native_type is not None:
        issue["type"] = {"name": native_type}
    return issue


class PlanTests(unittest.TestCase):
    """Exercise the triage decision logic with synthetic issue payloads."""

    def test_complete_issue_without_triage_label_is_noop(self) -> None:
        """Complete metadata needs no action."""
        issue = make_issue(["bug"], "Bug")
        self.assertEqual(("none", False), issue_triage_bot.plan(issue))

    def test_incomplete_issue_gets_label_and_comment(self) -> None:
        """An untriaged issue is labeled and commented exactly once."""
        issue = make_issue([])
        self.assertEqual(("add", True), issue_triage_bot.plan(issue))

    def test_complete_issue_removes_triage_label(self) -> None:
        """Once metadata is complete, the triage label is removed."""
        issue = make_issue(["needs-triage", "enhancement"], "Feature")
        self.assertEqual(("remove", False), issue_triage_bot.plan(issue))

    def test_incomplete_but_marked_issue_is_noop(self) -> None:
        """Repeated events do not spam comments or duplicate labels."""
        issue = make_issue(["needs-triage"])
        self.assertEqual(("none", False), issue_triage_bot.plan(issue))

    def test_type_label_without_native_type_is_incomplete(self) -> None:
        """A type label alone does not satisfy EG-GIT-17."""
        issue = make_issue(["bug"])
        self.assertEqual(("add", True), issue_triage_bot.plan(issue))

    def test_native_type_without_type_label_is_incomplete(self) -> None:
        """A native type alone does not satisfy EG-GIT-17."""
        issue = make_issue(["needs-triage"], "Task")
        self.assertFalse(issue_triage_bot.metadata_complete(issue))
        self.assertEqual(("none", False), issue_triage_bot.plan(issue))


class ApiTests(unittest.TestCase):
    """Exercise GitHub API response decoding."""

    def test_json_response_body_is_returned(self) -> None:
        """A JSON response body is decoded for the issue state re-fetch."""
        response = MagicMock()
        response.read.return_value = b'{"number": 42}'
        urlopen = MagicMock()
        urlopen.return_value.__enter__.return_value = response
        with patch.object(issue_triage_bot.urllib.request, "urlopen", urlopen):
            issue = issue_triage_bot.api("GET", "/issues/42", "fake", "owner/repo")
        self.assertEqual({"number": 42}, issue)


class MainTests(unittest.TestCase):
    """Exercise the entry point with a stale payload and a mocked API re-fetch."""

    def run_main(
        self,
        current_issue: dict,
        payload_issue: dict | None = None,
        api_side_effect: Exception | None = None,
        env_extra: dict | None = None,
    ) -> tuple[int, str, list, list]:
        """Run main() with an event snapshot and a mocked API re-fetch."""
        if payload_issue is None:
            payload_issue = current_issue
        event = json.dumps({"issue": payload_issue})
        calls: list = []
        sleeps: list = []

        def fake_api(method, path, token, repo, payload=None):
            calls.append((method, path, payload))
            if api_side_effect is not None:
                raise api_side_effect
            if method == "GET" and path == f"/issues/{current_issue['number']}":
                return current_issue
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
            patch.dict(os.environ, env, clear=True),
            patch("builtins.open", mock_open(read_data=event)),
            patch.object(issue_triage_bot, "api", side_effect=fake_api),
            patch.object(issue_triage_bot.time, "sleep", side_effect=lambda seconds: sleeps.append(seconds)),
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
        status, output, calls, sleeps = self.run_main(make_issue([]), env_extra={"TRIAGE_DELAY_SECONDS": "abc"})
        self.assertEqual(2, status)
        self.assertIn("TRIAGE_DELAY_SECONDS must be a number", output)
        self.assertEqual([], calls)
        self.assertEqual([], sleeps)

    def test_negative_delay_fails_config(self) -> None:
        """A negative delay is a configuration error."""
        status, output, calls, sleeps = self.run_main(make_issue([]), env_extra={"TRIAGE_DELAY_SECONDS": "-5"})
        self.assertEqual(2, status)
        self.assertIn("TRIAGE_DELAY_SECONDS must not be negative", output)
        self.assertEqual([], calls)
        self.assertEqual([], sleeps)

    def test_delay_sleeps_before_refetch(self) -> None:
        """The configured delay is slept before the current state is fetched."""
        status, _, calls, sleeps = self.run_main(
            make_issue(["bug"], "Bug"), env_extra={"TRIAGE_DELAY_SECONDS": "30"}
        )
        self.assertEqual(0, status)
        self.assertEqual([30.0], sleeps)
        self.assertEqual("GET", calls[0][0])

    def test_add_flow_labels_and_comments(self) -> None:
        """An untriaged issue triggers label creation, label add, and comment."""
        status, output, calls, _ = self.run_main(make_issue([]))
        self.assertEqual(0, status)
        self.assertEqual(["GET", "POST", "POST", "POST"], [call[0] for call in calls])
        self.assertEqual("/labels", calls[1][1])
        self.assertEqual("/issues/42/labels", calls[2][1])
        self.assertEqual("/issues/42/comments", calls[3][1])
        self.assertIn("needs-triage", output)

    def test_remove_flow_deletes_label_without_comment(self) -> None:
        """A completed issue only loses the triage label."""
        status, _, calls, _ = self.run_main(make_issue(["needs-triage", "bug"], "Bug"))
        self.assertEqual(0, status)
        self.assertEqual(
            [("GET", "/issues/42", None), ("DELETE", "/issues/42/labels/needs-triage", None)], calls
        )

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
        self.assertEqual(["GET", "POST", "POST", "POST"], [call[0] for call in calls])

    def test_api_error_never_fails_the_run(self) -> None:
        """API errors produce a warning but exit code 0 (no failure emails)."""
        status, output, _, _ = self.run_main(make_issue([]), api_side_effect=RuntimeError("boom"))
        self.assertEqual(0, status)
        self.assertIn("WARNING", output)


if __name__ == "__main__":
    unittest.main()
