# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Tests for the aggregate needs-result evaluation (EG-DEV-50)."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path
import aggregate_eval


def needs_json(results: dict[str, str]) -> str:
    """Build a needs-context JSON string from job->result mappings.

    Args:
        results (dict[str, str]): Mapping of job ID to suite result.

    Returns:
        str: JSON document mirroring the GitHub `needs` context shape.
    """
    return json.dumps({job: {"result": result} for job, result in results.items()})


class EvaluateTests(unittest.TestCase):
    """Exercise the evaluate() function directly."""

    def test_all_success_on_pull_request_passes(self) -> None:
        needs = {"a": {"result": "success"}, "b": {"result": "success"}}
        ok, failures = aggregate_eval.evaluate(needs, "pull_request")
        self.assertTrue(ok)
        self.assertEqual([], failures)

    def test_failure_on_pull_request_fails(self) -> None:
        needs = {"a": {"result": "success"}, "b": {"result": "failure"}}
        ok, failures = aggregate_eval.evaluate(needs, "pull_request")
        self.assertFalse(ok)
        self.assertEqual(["b=failure"], failures)

    def test_cancelled_on_pull_request_fails(self) -> None:
        needs = {"a": {"result": "cancelled"}}
        ok, failures = aggregate_eval.evaluate(needs, "pull_request")
        self.assertFalse(ok)
        self.assertEqual(["a=cancelled"], failures)

    def test_skipped_on_pull_request_fails(self) -> None:
        """A skipped suite on PR is never acceptable (missing evidence)."""
        needs = {"a": {"result": "success"}, "b": {"result": "skipped"}}
        ok, failures = aggregate_eval.evaluate(needs, "pull_request")
        self.assertFalse(ok)
        self.assertEqual(["b=skipped"], failures)

    def test_all_success_on_push_passes(self) -> None:
        needs = {"a": {"result": "success"}, "b": {"result": "success"}}
        ok, failures = aggregate_eval.evaluate(needs, "push")
        self.assertTrue(ok)

    def test_legitimate_skip_on_push_passes(self) -> None:
        """PR-only jobs are legitimately skipped on push to main."""
        needs = {
            "a": {"result": "success"},
            "branch-name": {"result": "skipped"},
            "pr-reference": {"result": "skipped"},
        }
        ok, failures = aggregate_eval.evaluate(needs, "push")
        self.assertTrue(ok)
        self.assertEqual([], failures)

    def test_failure_on_push_fails(self) -> None:
        needs = {"a": {"result": "failure"}, "b": {"result": "success"}}
        ok, failures = aggregate_eval.evaluate(needs, "push")
        self.assertFalse(ok)
        self.assertEqual(["a=failure"], failures)

    def test_cancelled_on_push_fails(self) -> None:
        needs = {"a": {"result": "cancelled"}}
        ok, failures = aggregate_eval.evaluate(needs, "push")
        self.assertFalse(ok)
        self.assertEqual(["a=cancelled"], failures)

    def test_missing_result_fails(self) -> None:
        """A need entry without a result is treated as unknown and fails."""
        needs: dict[str, dict[str, str]] = {"a": {}}
        ok, failures = aggregate_eval.evaluate(needs, "pull_request")
        self.assertFalse(ok)
        self.assertEqual(["a=unknown"], failures)

    def test_multiple_failures_all_reported(self) -> None:
        needs = {
            "a": {"result": "failure"},
            "b": {"result": "cancelled"},
            "c": {"result": "success"},
        }
        ok, failures = aggregate_eval.evaluate(needs, "pull_request")
        self.assertFalse(ok)
        self.assertEqual(2, len(failures))
        self.assertIn("a=failure", failures)
        self.assertIn("b=cancelled", failures)

    def test_empty_needs_passes(self) -> None:
        ok, failures = aggregate_eval.evaluate({}, "pull_request")
        self.assertTrue(ok)
        self.assertEqual([], failures)


class MainTests(unittest.TestCase):
    """Exercise the CLI entry point."""

    def run_main(self, needs: str, event: str) -> tuple[int, str]:
        """Run the CLI entry point with patched argv and captured stdout.

        Args:
            needs (str): Needs-context JSON string passed as first argument.
            event (str): Event name passed as second argument.

        Returns:
            tuple[int, str]: The exit code and the captured stdout text.
        """
        output = io.StringIO()
        with (
            patch("sys.argv", ["aggregate_eval.py", needs, event]),
            redirect_stdout(output),
        ):
            status = aggregate_eval.main()
        return status, output.getvalue()

    def test_success_exit_zero(self) -> None:
        status, out = self.run_main(
            needs_json({"a": "success"}), "pull_request"
        )
        self.assertEqual(0, status)
        self.assertIn("All suites green", out)

    def test_failure_exit_one(self) -> None:
        status, out = self.run_main(
            needs_json({"a": "failure"}), "pull_request"
        )
        self.assertEqual(1, status)
        self.assertIn("Not all suites green", out)
        self.assertIn("a=failure", out)

    def test_invalid_json_exit_two(self) -> None:
        status, out = self.run_main("{invalid", "pull_request")
        self.assertEqual(2, status)
        self.assertIn("invalid needs JSON", out)

    def test_wrong_args_exit_two(self) -> None:
        output = io.StringIO()
        with (
            patch("sys.argv", ["aggregate_eval.py"]),
            redirect_stdout(output),
        ):
            status = aggregate_eval.main()
        self.assertEqual(2, status)
        self.assertIn("Usage", output.getvalue())

    def test_skipped_on_pr_exit_one(self) -> None:
        """A skipped need on pull_request is a red aggregate."""
        status, out = self.run_main(
            needs_json({"e2e-playwright": "skipped"}), "pull_request"
        )
        self.assertEqual(1, status)
        self.assertIn("e2e-playwright=skipped", out)

    def test_legitimate_skip_on_push_exit_zero(self) -> None:
        status, out = self.run_main(
            needs_json({"a": "success", "branch-name": "skipped"}), "push"
        )
        self.assertEqual(0, status)


if __name__ == "__main__":
    unittest.main()
