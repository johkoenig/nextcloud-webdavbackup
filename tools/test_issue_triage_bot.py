# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Tests for the issue triage bot (EG-GIT-17)."""

import io
import json
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import mock_open, patch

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


class MainTests(unittest.TestCase):
    """Exercise the entry point with mocked environment and API."""

    def run_main(self, issue: dict, api_side_effect=None) -> tuple[int, str, list]:
        """Run main() against a synthetic event payload and mocked API."""
        event = json.dumps({"issue": issue})
        calls: list = []

        def fake_api(method, path, token, repo, payload=None):
            calls.append((method, path, payload))
            if api_side_effect is not None:
                raise api_side_effect

        output = io.StringIO()
        with (
            patch.dict(
                os.environ,
                {
                    "GITHUB_TOKEN": "fake",
                    "GITHUB_REPOSITORY": "owner/repo",
                    "GITHUB_EVENT_PATH": "event.json",
                },
            ),
            patch("builtins.open", mock_open(read_data=event)),
            patch.object(issue_triage_bot, "api", side_effect=fake_api),
            redirect_stdout(output),
        ):
            status = issue_triage_bot.main()
        return status, output.getvalue(), calls

    def test_missing_token_fails_with_permission_message(self) -> None:
        """A missing token is a configuration error and fails with guidance."""
        output = io.StringIO()
        with patch.dict(os.environ, {}, clear=True), redirect_stdout(output):
            status = issue_triage_bot.main()
        self.assertEqual(2, status)
        self.assertIn("issues: write", output.getvalue())

    def test_add_flow_labels_and_comments(self) -> None:
        """An untriaged issue triggers label creation, label add, and comment."""
        status, output, calls = self.run_main(make_issue([]))
        self.assertEqual(0, status)
        methods = [call[0] for call in calls]
        self.assertEqual(["POST", "POST", "POST"], methods)
        self.assertEqual("/labels", calls[0][1])
        self.assertEqual("/issues/42/labels", calls[1][1])
        self.assertEqual("/issues/42/comments", calls[2][1])
        self.assertIn("needs-triage", output)

    def test_remove_flow_deletes_label_without_comment(self) -> None:
        """A completed issue only loses the triage label."""
        status, _, calls = self.run_main(make_issue(["needs-triage", "bug"], "Bug"))
        self.assertEqual(0, status)
        self.assertEqual([("DELETE", "/issues/42/labels/needs-triage", None)], calls)

    def test_noop_flow_calls_no_api(self) -> None:
        """A complete unmarked issue triggers no API calls."""
        status, output, calls = self.run_main(make_issue(["bug"], "Bug"))
        self.assertEqual(0, status)
        self.assertEqual([], calls)
        self.assertIn("nothing to do", output)

    def test_api_error_never_fails_the_run(self) -> None:
        """API errors produce a warning but exit code 0 (no failure emails)."""
        status, output, _ = self.run_main(make_issue([]), api_side_effect=RuntimeError("boom"))
        self.assertEqual(0, status)
        self.assertIn("WARNING", output)


if __name__ == "__main__":
    unittest.main()
