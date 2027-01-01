# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Tests for item metadata validation (EG-DEV-31, #160, #161, #242)."""

import io
import json
import os
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import item_event
from check_item_metadata import main, validate_labels, validate_type


def make_issue(issue_type: str | None, labels: tuple[str, ...]) -> dict[str, object]:
    """Build a synthetic GitHub issue payload with the supplied metadata.

    Args:
        issue_type (str | None): Native issue type name, or None for a missing type.
        labels (tuple[str, ...]): Label names to attach to the issue.

    Returns:
        dict[str, object]: Synthetic payload with `type` and `labels` keys.
    """
    return {
        "type": {"name": issue_type} if issue_type else None,
        "labels": [{"name": label} for label in labels],
    }


def make_pr(labels: tuple[str, ...], body: str = "Closes #1") -> dict[str, object]:
    """Build a synthetic pull request payload.

    Args:
        labels (tuple[str, ...]): Label names to attach to the pull request.
        body (str): Pull request body text.

    Returns:
        dict[str, object]: Synthetic payload with labels and body keys.
    """
    return {
        "labels": [{"name": label} for label in labels],
        "body": body,
        "user": {"login": "johkoenig"},
    }


def run_main_event(
    payload: dict[str, object], env_extra: dict[str, str] | None = None
) -> tuple[int, str]:
    """Run main() on a synthetic event payload.

    Args:
        payload (dict[str, object]): Event payload written to a temporary event file.
        env_extra (dict[str, str] | None): Extra environment variables for the run.

    Returns:
        tuple[int, str]: Exit code of main() and its printed output.
    """
    with TemporaryDirectory() as directory:
        event_path = Path(directory) / "event.json"
        event_path.write_text(json.dumps(payload), encoding="utf-8")
        env = {"GITHUB_EVENT_PATH": str(event_path)}
        if env_extra:
            env.update(env_extra)
        output = io.StringIO()
        with patch.dict(os.environ, env, clear=True), redirect_stdout(output):
            code = main()
        return code, output.getvalue()


class TypeValidationTests(unittest.TestCase):
    """Cover the independent native type validation."""

    def test_valid_native_types_pass(self) -> None:
        """Every native type from the contract passes."""
        for issue_type in ("Bug", "Feature", "Task"):
            with self.subTest(issue_type=issue_type):
                self.assertEqual([], validate_type(make_issue(issue_type, ())))

    def test_missing_or_unknown_native_type_fails(self) -> None:
        """A missing type and a type outside the contract both fail."""
        for issue_type in (None, "Other"):
            with self.subTest(issue_type=issue_type):
                errors = validate_type(make_issue(issue_type, ("bug",)))
                self.assertTrue(any("native issue type" in error for error in errors))


class LabelValidationTests(unittest.TestCase):
    """Cover the independent label validation with the split triage markers."""

    def test_any_content_label_satisfies_the_requirement(self) -> None:
        """Any label except the triage markers satisfies the label requirement."""
        variants = (
            ("bug", "ci"),
            ("feature",),
            ("area/api",),
            ("dependencies",),
            ("documentation",),
        )
        for labels in variants:
            with self.subTest(labels=labels):
                self.assertEqual([], validate_labels(make_issue("Task", labels)))

    def test_label_is_required_independently(self) -> None:
        """A native type alone does not satisfy the label requirement."""
        errors = validate_labels(make_issue("Task", ()))
        self.assertTrue(any("label" in error for error in errors))

    def test_triage_markers_do_not_count(self) -> None:
        """Only triage markers do not satisfy the label requirement."""
        for marker in ("needs-type", "needs-label"):
            with self.subTest(marker=marker):
                errors = validate_labels(make_issue("Task", (marker,)))
                self.assertTrue(any("label" in error for error in errors))

    def test_pull_request_requires_labels_but_no_native_type(self) -> None:
        """Pull requests require a label and do not require a native type."""
        self.assertEqual([], validate_labels(make_pr(("enhancement",))))
        errors = validate_labels(make_pr(()))
        self.assertTrue(any("label" in error for error in errors))

    def test_triage_marker_pull_request_label_does_not_count(self) -> None:
        """A pull request carrying only a triage marker fails the label requirement."""
        errors = validate_labels(make_pr(("needs-label",)))
        self.assertTrue(any("label" in error for error in errors))

    def test_dependabot_pull_request_labels_pass(self) -> None:
        """Automated dependency updates carry the dependencies label (EG-DEV-31)."""
        self.assertEqual(
            [], validate_labels(make_pr(("dependencies", "github_actions")))
        )


class DispatchTests(unittest.TestCase):
    """Cover the event-action dispatch of the independent checks (#242)."""

    def test_typed_event_validates_only_the_type(self) -> None:
        """A typed event passes with a valid type even when all labels are missing."""
        code, _ = run_main_event({"action": "typed", "issue": make_issue("Bug", ())})
        self.assertEqual(0, code)

    def test_typed_event_fails_on_missing_type(self) -> None:
        """A typed event fails when the native type is missing."""
        code, output = run_main_event(
            {"action": "typed", "issue": make_issue(None, ("bug",))}
        )
        self.assertEqual(1, code)
        self.assertIn("native issue type", output)

    def test_untyped_event_validates_only_the_type(self) -> None:
        """An untyped event ignores missing labels and validates only the type."""
        code, _ = run_main_event({"action": "untyped", "issue": make_issue("Task", ())})
        self.assertEqual(0, code)

    def test_labeled_event_validates_only_the_labels(self) -> None:
        """A labeled event passes with a content label even when the type is missing."""
        code, _ = run_main_event(
            {"action": "labeled", "issue": make_issue(None, ("enhancement",))}
        )
        self.assertEqual(0, code)

    def test_labeled_event_fails_on_missing_labels(self) -> None:
        """A labeled event fails when no content label is attached."""
        code, output = run_main_event(
            {"action": "labeled", "issue": make_issue("Bug", ())}
        )
        self.assertEqual(1, code)
        self.assertIn("label", output)

    def test_unlabeled_event_validates_only_the_labels(self) -> None:
        """An unlabeled event ignores a missing type and validates only the labels."""
        code, _ = run_main_event(
            {"action": "unlabeled", "issue": make_issue(None, ("bug",))}
        )
        self.assertEqual(0, code)

    def test_opened_event_validates_both_aspects(self) -> None:
        """An opened event validates type and labels together."""
        code, output = run_main_event(
            {"action": "opened", "issue": make_issue(None, ())}
        )
        self.assertEqual(1, code)
        self.assertIn("native issue type", output)
        self.assertIn("label", output)

    def test_opened_event_passes_with_complete_metadata(self) -> None:
        """An opened event passes when type and a content label are set."""
        code, _ = run_main_event(
            {"action": "opened", "issue": make_issue("Feature", ("enhancement",))}
        )
        self.assertEqual(0, code)

    def test_edited_event_validates_both_aspects(self) -> None:
        """An edited event validates both aspects like an opened event."""
        code, _ = run_main_event(
            {"action": "edited", "issue": make_issue("Task", ("documentation",))}
        )
        self.assertEqual(0, code)

    def test_main_accepts_a_dependabot_pull_request_event(self) -> None:
        """The workflow entry point accepts dependabot pull request labels."""
        code, _ = run_main_event(
            {"pull_request": make_pr(("dependencies", "github_actions"))}
        )
        self.assertEqual(0, code)

    def test_main_validates_a_pull_request_event(self) -> None:
        """The workflow entry point also validates pull request labels."""
        code, _ = run_main_event({"pull_request": make_pr(("enhancement",))})
        self.assertEqual(0, code)

    def test_main_requires_event_path(self) -> None:
        """The metadata CLI reports a missing event path as not executed."""
        with patch.dict(os.environ, {}, clear=True), redirect_stdout(io.StringIO()):
            self.assertEqual(2, main())

    def test_main_rejects_malformed_event(self) -> None:
        """Malformed JSON produces a sanitized error and a nonzero status."""
        with TemporaryDirectory() as directory:
            event_path = Path(directory) / "event.json"
            event_path.write_text("{", encoding="utf-8")
            with (
                patch.dict(
                    os.environ, {"GITHUB_EVENT_PATH": str(event_path)}, clear=True
                ),
                redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(2, main())

    def test_main_rejects_event_without_subject(self) -> None:
        """An event without an issue or pull request is rejected."""
        code, _ = run_main_event({})
        self.assertEqual(2, code)

    def test_main_reports_invalid_metadata(self) -> None:
        """Invalid issue metadata is printed as a structured validation error."""
        code, output = run_main_event(
            {"action": "opened", "issue": make_issue("Task", ())}
        )
        self.assertEqual(1, code)
        self.assertIn("label", output)


class SettlingTests(unittest.TestCase):
    """Opened and unlabeled pull request events are settled and re-fetched before validation."""

    def run_settled_main(
        self,
        action: str,
        snapshot_labels: tuple[str, ...],
        fresh_labels: tuple[str, ...],
    ) -> tuple[int, list[float]]:
        """Run main() on an opened event with a mocked re-fetch.

        Args:
            action (str): GitHub event action.
            snapshot_labels (tuple[str, ...]): Labels in the event snapshot.
            fresh_labels (tuple[str, ...]): Labels returned by the mocked re-fetch.

        Returns:
            tuple[int, list[float]]: Exit code of main() and the requested sleeps.
        """
        with TemporaryDirectory() as directory:
            event_path = Path(directory) / "event.json"
            event = {
                "action": action,
                "pull_request": dict(make_pr(snapshot_labels), number=42),
            }
            event_path.write_text(json.dumps(event), encoding="utf-8")
            env = {
                "GITHUB_EVENT_PATH": str(event_path),
                "ITEM_SETTLE_DELAY_SECONDS": "30",
                "GITHUB_TOKEN": "fake",
                "GITHUB_REPOSITORY": "owner/repo",
            }
            sleeps: list[float] = []
            with (
                patch.dict(os.environ, env, clear=True),
                patch.object(
                    time, "sleep", side_effect=lambda seconds: sleeps.append(seconds)
                ),
                patch.object(
                    item_event, "fetch_pull_request", return_value=make_pr(fresh_labels)
                ),
                redirect_stdout(io.StringIO()),
            ):
                code = main()
            return code, sleeps

    def test_opened_event_uses_fresh_labels(self) -> None:
        """Labels set right after opening win over the empty snapshot."""
        code, sleeps = self.run_settled_main("opened", (), ("bug",))
        self.assertEqual(0, code)
        self.assertEqual([30.0], sleeps)

    def test_opened_event_fresh_snapshot_can_fail(self) -> None:
        """A fresh payload without labels fails even when the snapshot had labels."""
        code, _ = self.run_settled_main("opened", ("bug",), ())
        self.assertEqual(1, code)

    def test_unlabeled_event_uses_fresh_labels(self) -> None:
        """Labels set right after an unlabeled event win over the snapshot."""
        code, sleeps = self.run_settled_main("unlabeled", (), ("bug",))
        self.assertEqual(0, code)
        self.assertEqual([30.0], sleeps)

    def test_other_actions_skip_settling(self) -> None:
        """Non-settled actions validate the snapshot without sleeping."""
        for action in ("synchronize", "labeled"):
            with self.subTest(action=action):
                code, sleeps = self.run_settled_main(action, ("bug",), ())
                self.assertEqual(0, code)
                self.assertEqual([], sleeps)

    def test_api_failure_fails_closed(self) -> None:
        """A failing re-fetch is a blocking configuration error, not a pass."""
        with TemporaryDirectory() as directory:
            event_path = Path(directory) / "event.json"
            event = {"action": "opened", "pull_request": dict(make_pr(()), number=42)}
            event_path.write_text(json.dumps(event), encoding="utf-8")
            env = {
                "GITHUB_EVENT_PATH": str(event_path),
                "ITEM_SETTLE_DELAY_SECONDS": "30",
                "GITHUB_TOKEN": "fake",
                "GITHUB_REPOSITORY": "owner/repo",
            }
            with (
                patch.dict(os.environ, env, clear=True),
                patch.object(time, "sleep"),
                patch.object(
                    item_event, "fetch_pull_request", side_effect=RuntimeError("boom")
                ),
                redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(2, main())


if __name__ == "__main__":
    unittest.main()
