# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Tests for the pull request event refresh helper."""

import io
import json
import os
import time
import unittest
from contextlib import redirect_stdout
from typing import Any, cast
from unittest.mock import mock_open, patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import pr_event_refresh


def make_pull_request(labels: list[str], number: int = 42, body: str = "Closes #95") -> dict[str, Any]:
    """Build a synthetic pull request payload.

    Args:
        labels (list[str]): Names of the labels attached to the pull request.
        number (int): Pull request number used in API paths.
        body (str): Pull request body text.

    Returns:
        dict[str, Any]: Pull request payload in the shape the GitHub API returns.
    """
    return {"number": number, "labels": [{"name": name} for name in labels], "body": body}


def make_event(action: str, pull_request: dict[str, Any]) -> dict[str, Any]:
    """Build a synthetic pull_request event payload.

    Args:
        action (str): Event action, for example "opened" or "synchronize".
        pull_request (dict[str, Any]): Pull request object inside the event.

    Returns:
        dict[str, Any]: Event payload in the shape GitHub sends.
    """
    return {"action": action, "pull_request": pull_request}


class MainTests(unittest.TestCase):
    """Exercise the entry point with synthetic event payloads and a mocked API."""

    def run_main(
        self,
        event: dict[str, Any],
        api_response: dict[str, Any] | None = None,
        api_side_effect: Exception | None = None,
        env_extra: dict[str, str] | None = None,
    ) -> tuple[int, str, list[tuple[str, str]], list[float], list[str]]:
        """Run main() with a mocked event file and a mocked API re-fetch.

        Args:
            event (dict[str, Any]): Event payload served from GITHUB_EVENT_PATH.
            api_response (dict[str, Any] | None): Pull request returned by the mocked
                API GET, or None to reuse the event's pull_request object.
            api_side_effect (Exception | None): Exception raised by the mocked API
                call, or None for a normal response.
            env_extra (dict[str, str] | None): Extra environment variables for the run.

        Returns:
            tuple[int, str, list[tuple[str, str]], list[float], list[str]]:
                (status, output, api_calls, sleeps, written_chunks) where api_calls
                holds (method, path) tuples, sleeps holds the requested delay values,
                and written_chunks holds raw text written to GITHUB_EVENT_PATH.
        """
        event_json = json.dumps(event)
        calls: list[tuple[str, str]] = []
        sleeps: list[float] = []
        written_chunks: list[str] = []
        current_pr = api_response if api_response is not None else event.get("pull_request", {})

        def fake_api_get(path: str, token: str, repo: str) -> dict[str, Any] | None:
            calls.append(("GET", path))
            if api_side_effect is not None:
                raise api_side_effect
            return current_pr

        read_mock = mock_open(read_data=event_json)

        def dual_open(file: str, mode: str = "r", **kwargs: Any) -> Any:
            if file == "event.json" and "w" in mode:
                write_mock = mock_open()
                handle = write_mock(file, mode, **kwargs)
                original_write = handle.write

                def capturing_write(data: str) -> Any:
                    written_chunks.append(data)
                    return original_write(data)

                handle.write = capturing_write
                return handle
            return read_mock(file, mode, **kwargs)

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
            patch("builtins.open", side_effect=dual_open),
            patch.object(pr_event_refresh, "api_get", side_effect=fake_api_get),
            patch.object(time, "sleep", side_effect=lambda seconds: sleeps.append(seconds)),
            redirect_stdout(output),
        ):
            status = pr_event_refresh.main()
        return status, output.getvalue(), calls, sleeps, written_chunks

    def written_event(self, chunks: list[str]) -> dict[str, Any]:
        """Join written chunks and parse them as the refreshed event payload.

        Args:
            chunks (list[str]): Raw text fragments captured from writes to
                GITHUB_EVENT_PATH during the test run.

        Returns:
            dict[str, Any]: The refreshed event payload parsed from the
                concatenated chunks.
        """
        return cast(dict[str, Any], json.loads("".join(chunks)))

    def test_missing_token_fails_with_permission_message(self) -> None:
        """A missing token is a configuration error and fails with guidance."""
        output = io.StringIO()
        with patch.dict(os.environ, {}, clear=True), redirect_stdout(output):
            status = pr_event_refresh.main()
        self.assertEqual(2, status)
        self.assertIn("pull-requests: read", output.getvalue())

    def test_missing_event_path_fails(self) -> None:
        """A missing GITHUB_EVENT_PATH is a configuration error."""
        output = io.StringIO()
        env = {"GITHUB_TOKEN": "fake", "GITHUB_REPOSITORY": "owner/repo"}
        with patch.dict(os.environ, env, clear=True), redirect_stdout(output):
            status = pr_event_refresh.main()
        self.assertEqual(2, status)
        self.assertIn("GITHUB_EVENT_PATH", output.getvalue())

    def test_invalid_delay_fails_config(self) -> None:
        """A non-numeric delay is a configuration error."""
        event = make_event("opened", make_pull_request(["enhancement"]))
        status, output, _, _, _ = self.run_main(event, env_extra={"PR_REFRESH_DELAY_SECONDS": "abc"})
        self.assertEqual(2, status)
        self.assertIn("PR_REFRESH_DELAY_SECONDS", output)

    def test_negative_delay_fails_config(self) -> None:
        """A negative delay is a configuration error."""
        event = make_event("opened", make_pull_request(["enhancement"]))
        status, output, _, _, _ = self.run_main(event, env_extra={"PR_REFRESH_DELAY_SECONDS": "-5"})
        self.assertEqual(2, status)
        self.assertIn("PR_REFRESH_DELAY_SECONDS", output)

    def test_synchronize_action_is_noop(self) -> None:
        """On synchronize there is no delay and no API call."""
        event = make_event("synchronize", make_pull_request(["enhancement"]))
        status, output, calls, sleeps, written = self.run_main(event)
        self.assertEqual(0, status)
        self.assertEqual([], calls)
        self.assertEqual([], sleeps)
        self.assertEqual([], written)
        self.assertIn("SKIP", output)

    def test_reopened_action_is_noop(self) -> None:
        """On reopened there is no delay and no API call."""
        event = make_event("reopened", make_pull_request(["enhancement"]))
        status, output, calls, sleeps, written = self.run_main(event)
        self.assertEqual(0, status)
        self.assertEqual([], calls)
        self.assertEqual([], sleeps)
        self.assertEqual([], written)
        self.assertIn("SKIP", output)

    def test_opened_waits_and_refetches(self) -> None:
        """On opened the helper sleeps for the delay and re-fetches the PR."""
        stale_pr = make_pull_request([])
        fresh_pr = make_pull_request(["enhancement", "ci"])
        event = make_event("opened", stale_pr)
        status, output, calls, sleeps, written = self.run_main(
            event, api_response=fresh_pr, env_extra={"PR_REFRESH_DELAY_SECONDS": "30"}
        )
        self.assertEqual(0, status)
        self.assertEqual([30.0], sleeps)
        self.assertEqual([("GET", "/pulls/42")], calls)
        self.assertIn("Refreshed", output)
        refreshed = self.written_event(written)
        self.assertEqual(fresh_pr, refreshed["pull_request"])

    def test_opened_default_delay_is_30_seconds(self) -> None:
        """Without configuration the delay defaults to 30 seconds."""
        event = make_event("opened", make_pull_request(["enhancement"]))
        status, _, calls, sleeps, _ = self.run_main(event)
        self.assertEqual(0, status)
        self.assertEqual([30.0], sleeps)
        self.assertEqual([("GET", "/pulls/42")], calls)

    def test_opened_zero_delay_still_refetches(self) -> None:
        """A zero delay skips the sleep but still re-fetches."""
        event = make_event("opened", make_pull_request([]))
        fresh_pr = make_pull_request(["bug"])
        status, _, calls, sleeps, _ = self.run_main(
            event, api_response=fresh_pr, env_extra={"PR_REFRESH_DELAY_SECONDS": "0"}
        )
        self.assertEqual(0, status)
        self.assertEqual([], sleeps)
        self.assertEqual([("GET", "/pulls/42")], calls)

    def test_stale_snapshot_is_replaced(self) -> None:
        """The re-fetched PR wins over the stale event snapshot."""
        stale_pr = make_pull_request([], body="no issue ref")
        fresh_pr = make_pull_request(["enhancement"], body="Closes #95")
        event = make_event("opened", stale_pr)
        status, _, _, _, written = self.run_main(event, api_response=fresh_pr)
        self.assertEqual(0, status)
        refreshed = self.written_event(written)
        self.assertEqual(
            ["enhancement"], [label["name"] for label in refreshed["pull_request"]["labels"]]
        )
        self.assertEqual("Closes #95", refreshed["pull_request"]["body"])

    def test_api_error_fails_closed(self) -> None:
        """An API error exits non-zero so checks never run on stale data."""
        event = make_event("opened", make_pull_request(["enhancement"]))
        status, output, _, _, _ = self.run_main(event, api_side_effect=RuntimeError("boom"))
        self.assertEqual(2, status)
        self.assertIn("ERROR", output)

    def test_missing_pull_request_number_fails(self) -> None:
        """An opened event without a PR number is a configuration error."""
        event = {"action": "opened", "pull_request": {"labels": []}}
        status, output, _, _, _ = self.run_main(event)
        self.assertEqual(2, status)
        self.assertIn("ERROR", output)

    def test_non_object_api_response_fails_closed(self) -> None:
        """A non-object API response fails closed."""
        event = make_event("opened", make_pull_request(["enhancement"]))
        env = {
            "GITHUB_TOKEN": "fake",
            "GITHUB_REPOSITORY": "owner/repo",
            "GITHUB_EVENT_PATH": "event.json",
        }
        output = io.StringIO()
        with (
            patch.dict(os.environ, env),
            patch("builtins.open", mock_open(read_data=json.dumps(event))),
            patch.object(pr_event_refresh, "api_get", return_value=["not", "an", "object"]),
            patch.object(time, "sleep"),
            redirect_stdout(output),
        ):
            status = pr_event_refresh.main()
        self.assertEqual(2, status)
        self.assertIn("ERROR", output.getvalue())


if __name__ == "__main__":
    unittest.main()
