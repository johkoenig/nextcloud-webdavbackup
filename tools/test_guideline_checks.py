# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the executable guideline checks (EG-GIT-12, EG-GIT-16, EG-GIT-17, EG-GIT-21).

Run from the repository root: python3 -m unittest discover -s tools -p 'test_*.py'
"""

import io
import json
import os
import unittest
from contextlib import redirect_stdout
from unittest import mock

import check_ai_attribution
import check_branch_name
import check_guidelines_pin
import check_issue_metadata
import check_pr_reference
import guidelines_watch


class BranchNameTests(unittest.TestCase):
    """Cover allowed prefixes, optional issue numbers, and invalid forms."""

    def test_technical_prefixes_accept_issue_numbers(self) -> None:
        """Every documented technical prefix accepts the issue-number form."""
        for prefix in check_branch_name.TECHNICAL_PREFIXES:
            with self.subTest(prefix=prefix):
                self.assertTrue(check_branch_name.is_valid_branch_name(f"{prefix}/43-update-dependencies"))

    def test_author_initials_remain_valid(self) -> None:
        """Lowercase author initials remain a valid prefix variant."""
        self.assertTrue(check_branch_name.is_valid_branch_name("ab/42-fix-login-timeout"))
        self.assertTrue(check_branch_name.is_valid_branch_name("ab/fix-login"))

    def test_description_without_issue_number_is_valid(self) -> None:
        """The issue number is optional for every prefix."""
        self.assertTrue(check_branch_name.is_valid_branch_name("vibe/update-dependencies"))

    def test_dependabot_native_names_are_valid(self) -> None:
        """Native Dependabot names allow underscores, dots, and extra slashes."""
        valid_names = (
            "dependabot/composer/minor-patch-f20631150e",
            "dependabot/github_actions/minor-patch-30f8f9a2ab",
            "dependabot/github_actions/actions/checkout-7.0.1",
            "dependabot/npm_and_yarn/package-1.0.0",
        )
        for name in valid_names:
            with self.subTest(name=name):
                self.assertTrue(check_branch_name.is_valid_branch_name(name))

    def test_dependabot_native_names_stay_lowercase_and_nonempty(self) -> None:
        """Uppercase, empty, and incomplete native names remain invalid."""
        invalid_names = (
            "dependabot/github_actions/Actions/checkout-7.0.1",
            "dependabot/",
            "dependabot/github_actions/minor-patch-",
        )
        for name in invalid_names:
            with self.subTest(name=name):
                self.assertFalse(check_branch_name.is_valid_branch_name(name))

    def test_invalid_branch_names_fail(self) -> None:
        """Unknown prefixes, uppercase text, underscores, and missing slashes fail."""
        invalid_names = (
            "main",
            "random/42-update-dependencies",
            "vibe/43-Update-dependencies",
            "vibe/43-update_dependencies",
            "vibe/43-update-dependencies/extra",
            "Vibe/43-update-dependencies",
        )
        for name in invalid_names:
            with self.subTest(name=name):
                self.assertFalse(check_branch_name.is_valid_branch_name(name))


class AiAttributionTests(unittest.TestCase):
    """Cover the EG-GIT-21 hybrid authorship variants and their violations."""

    human = ("Johannes König", "dev@johkoenig.de")
    ai_tool = ("Mistral Vibe", "vibe@mistral.ai")

    def test_human_author_without_ai_is_valid(self) -> None:
        """A purely human commit needs no trailers."""
        self.assertEqual(check_ai_attribution.evaluate_commit(*self.human, "fix(core): change thing\n\nBody.\n"), [])

    def test_human_author_with_assisted_by_is_valid(self) -> None:
        """Variant A: human Author, Assisted-by line naming the model."""
        message = "feat(dav): add endpoint\n\nBody.\n\nAssisted-by: mistral-large-4-0\n"
        self.assertEqual(check_ai_attribution.evaluate_commit(*self.human, message), [])

    def test_human_author_with_ai_coauthor_fails(self) -> None:
        """Deprecated format: AI tool as Co-Author with human Author is rejected."""
        message = "feat(dav): add endpoint\n\nBody.\n\nCo-Authored-By: Mistral Vibe <vibe@mistral.ai>\nAI: mistral-large-4-0\n"
        errors = check_ai_attribution.evaluate_commit(*self.human, message)
        self.assertEqual(len(errors), 2)

    def test_human_author_with_ai_model_line_fails(self) -> None:
        """Deprecated format: AI: line with human Author is rejected."""
        message = "feat(dav): add endpoint\n\nBody.\n\nAI: mistral-large-4-0\n"
        errors = check_ai_attribution.evaluate_commit(*self.human, message)
        self.assertEqual(len(errors), 1)

    def test_ai_author_with_human_coauthor_and_model_line_is_valid(self) -> None:
        """Variant B: AI tool Author, human Co-Author plus AI model line."""
        message = "feat(dav): add endpoint\n\nBody.\n\nCo-Authored-By: Johannes König <dev@johkoenig.de>\nAI: mistral-large-4-0\n"
        self.assertEqual(check_ai_attribution.evaluate_commit(*self.ai_tool, message), [])

    def test_ai_author_without_model_line_fails(self) -> None:
        """Variant B: AI Author without the AI model line is a violation."""
        message = "feat(dav): add endpoint\n\nCo-Authored-By: Johannes König <dev@johkoenig.de>\n"
        self.assertEqual(len(check_ai_attribution.evaluate_commit(*self.ai_tool, message)), 1)

    def test_ai_author_without_coauthor_fails(self) -> None:
        """Variant B: AI Author without any Co-Authored-By trailer is a violation."""
        message = "feat(dav): add endpoint\n\nAI: mistral-large-4-0\n"
        self.assertEqual(len(check_ai_attribution.evaluate_commit(*self.ai_tool, message)), 1)

    def test_ai_author_with_assisted_by_fails(self) -> None:
        """Variant B: Assisted-by line with AI Author is rejected."""
        message = "feat(dav): add endpoint\n\nCo-Authored-By: Johannes König <dev@johkoenig.de>\nAssisted-by: mistral-large-4-0\n"
        errors = check_ai_attribution.evaluate_commit(*self.ai_tool, message)
        self.assertEqual(len(errors), 2)


class PrReferenceTests(unittest.TestCase):
    """Cover the EG-GIT-16 pull request issue reference."""

    def test_reference_keywords_pass(self) -> None:
        """Common reference keywords with an issue number pass."""
        for body in ("Closes #42", "fixes #42", "Refs #43", "Part of #43", "See references #7"):
            with self.subTest(body=body):
                self.assertTrue(check_pr_reference.has_issue_reference(body))

    def test_missing_or_malformed_reference_fails(self) -> None:
        """Bodies without an issue reference fail."""
        for body in ("", "No issue here", "Closes #abc", "Closes issue 42"):
            with self.subTest(body=body):
                self.assertFalse(check_pr_reference.has_issue_reference(body))

    def run_main(self, body: str, actor: str) -> int:
        """Run the entry point with a synthetic body and actor."""
        with (
            mock.patch.dict(os.environ, {"PR_BODY": body, "PR_ACTOR": actor}, clear=True),
            redirect_stdout(io.StringIO()),
        ):
            return check_pr_reference.main()

    def test_dependabot_actor_is_exempt(self) -> None:
        """Only the Dependabot actor receives the issue-reference exemption."""
        self.assertEqual(0, self.run_main("Bumps x from 1 to 2", "dependabot[bot]"))
        self.assertEqual(1, self.run_main("Bumps x from 1 to 2", "somebot[bot]"))

    def test_other_actors_still_need_a_reference(self) -> None:
        """The existing reference requirement remains unchanged for humans."""
        self.assertEqual(1, self.run_main("No issue here", "johkoenig"))
        self.assertEqual(0, self.run_main("Closes #42", "johkoenig"))


class IssueMetadataTests(unittest.TestCase):
    """Cover the EG-GIT-17 native type and type label layers."""

    def test_issue_with_type_and_type_label_passes(self) -> None:
        """A typed issue with a type label has no errors."""
        issue = {"type": {"name": "Bug"}, "labels": [{"name": "bug"}]}
        self.assertEqual(check_issue_metadata.validate_issue(issue), [])

    def test_issue_without_native_type_fails(self) -> None:
        """An issue without a native type fails even with labels."""
        issue = {"type": None, "labels": [{"name": "bug"}]}
        self.assertEqual(len(check_issue_metadata.validate_issue(issue)), 1)

    def test_issue_without_type_label_fails(self) -> None:
        """An issue with only area labels fails the type label requirement."""
        issue = {"type": {"name": "Task"}, "labels": [{"name": "security"}]}
        self.assertEqual(len(check_issue_metadata.validate_issue(issue)), 1)

    def test_pull_request_needs_only_type_label(self) -> None:
        """Pull requests are validated against their allowed type labels."""
        allowed = check_issue_metadata.PR_TYPE_LABELS
        self.assertEqual(check_issue_metadata.validate_labels({"labels": [{"name": "enhancement"}]}, allowed), [])
        self.assertEqual(len(check_issue_metadata.validate_labels({"labels": []}, allowed)), 1)
        self.assertEqual(len(check_issue_metadata.validate_labels({"labels": [{"name": "php"}]}, allowed)), 1)

    def test_dependencies_label_is_pr_only(self) -> None:
        """Dependency updates pass for PRs but not as an issue type label."""
        payload = {"labels": [{"name": "dependencies"}, {"name": "github_actions"}]}
        self.assertEqual(check_issue_metadata.validate_labels(payload, check_issue_metadata.PR_TYPE_LABELS), [])
        issue = {"type": {"name": "Task"}, "labels": [{"name": "dependencies"}]}
        self.assertEqual(len(check_issue_metadata.validate_issue(issue)), 1)

    def test_main_accepts_dependabot_pull_request_labels(self) -> None:
        """The entry point applies the PR-specific label set."""
        event = json.dumps({"pull_request": {"labels": [{"name": "dependencies"}, {"name": "php"}]}})
        with (
            mock.patch.dict(os.environ, {"GITHUB_EVENT_PATH": "event.json"}, clear=True),
            mock.patch("builtins.open", mock.mock_open(read_data=event)),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(0, check_issue_metadata.main())


class GuidelinesPinTests(unittest.TestCase):
    """Cover the single-source invariant of the guidelines pin."""

    pin = "v1.3.0"

    def texts(self, **overrides: str) -> dict[str, str]:
        """Return invariant-compliant reference texts, with optional overrides."""
        texts = {
            "AGENTS.md": "The pinned guidelines version is recorded in `.guidelines-version`.",
            "CONTRIBUTING.md": "pinned via `.guidelines-version`.",
            ".github/PULL_REQUEST_TEMPLATE.md": (
                "version pinned in `.guidelines-version`; see "
                "[conventions](https://github.com/johkoenig/engineering-guidelines/blob/main/code-review.md)"
            ),
        }
        texts.update(overrides)
        return texts

    def test_compliant_references_pass(self) -> None:
        """References to the pin file without a hardcoded version produce no errors."""
        self.assertEqual(check_guidelines_pin.evaluate_pin(self.pin, self.texts()), [])

    def test_missing_pin_reference_fails(self) -> None:
        """A reference file without a pin file reference fails."""
        errors = check_guidelines_pin.evaluate_pin(self.pin, self.texts(**{"AGENTS.md": "no reference here"}))
        self.assertEqual(len(errors), 1)

    def test_hardcoded_version_in_agents_fails(self) -> None:
        """Restating the version in AGENTS.md duplicates the pin file and fails."""
        errors = check_guidelines_pin.evaluate_pin(
            self.pin, self.texts(**{"AGENTS.md": "Pinned guidelines version: v1.0.0 (see `.guidelines-version`)."})
        )
        self.assertEqual(len(errors), 1)

    def test_hardcoded_version_in_contributing_fails(self) -> None:
        """Restating the version in CONTRIBUTING.md duplicates the pin file and fails."""
        errors = check_guidelines_pin.evaluate_pin(
            self.pin, self.texts(**{"CONTRIBUTING.md": "pinned at v1.0.0 via `.guidelines-version`."})
        )
        self.assertEqual(len(errors), 1)

    def test_versioned_template_link_fails(self) -> None:
        """A versioned guidelines link in the template duplicates the pin and fails."""
        errors = check_guidelines_pin.evaluate_pin(
            self.pin,
            self.texts(
                **{
                    ".github/PULL_REQUEST_TEMPLATE.md": (
                        "see `.guidelines-version` and "
                        "https://github.com/johkoenig/engineering-guidelines/blob/v1.3.0/code-review.md"
                    )
                }
            ),
        )
        self.assertEqual(len(errors), 1)

    def test_invalid_pin_format_fails(self) -> None:
        """A pin without the v-prefixed SemVer format fails."""
        self.assertEqual(len(check_guidelines_pin.evaluate_pin("1.3.0", self.texts())), 1)


class GuidelinesWatchTests(unittest.TestCase):
    """Cover the upstream version comparison and issue flow of the watch."""

    def test_parse_version(self) -> None:
        """Only plain vX.Y.Z tags parse; anything else is rejected."""
        self.assertEqual(guidelines_watch.parse_version("v1.3.0"), (1, 3, 0))
        self.assertIsNone(guidelines_watch.parse_version("1.3.0"))
        self.assertIsNone(guidelines_watch.parse_version("v1.3.0-rc1"))
        self.assertIsNone(guidelines_watch.parse_version("main"))

    def test_is_newer(self) -> None:
        """Strictly newer stable versions compare greater, everything else not."""
        self.assertTrue(guidelines_watch.is_newer("v1.3.0", "v1.0.0"))
        self.assertTrue(guidelines_watch.is_newer("v2.0.0", "v1.9.9"))
        self.assertFalse(guidelines_watch.is_newer("v1.3.0", "v1.3.0"))
        self.assertFalse(guidelines_watch.is_newer("v1.0.0", "v1.3.0"))
        self.assertFalse(guidelines_watch.is_newer("not-a-version", "v1.3.0"))

    def test_main_current_pin_needs_no_issue(self) -> None:
        """A current pin produces no issue and exits successfully."""
        with mock.patch.object(guidelines_watch, "read_pin", return_value="v1.3.0"), mock.patch.object(
            guidelines_watch, "run_gh", return_value="v1.3.0"
        ) as gh:
            self.assertEqual(guidelines_watch.main(), 0)
            self.assertEqual(gh.call_count, 1)

    def test_main_opens_issue_when_behind(self) -> None:
        """A newer upstream release opens exactly one typed issue."""
        calls = []

        def fake_gh(args: list[str]) -> str:
            calls.append(args)
            if args[0] == "api":
                return "v9.9.9"
            if args[1] == "list":
                return ""
            if args[1] == "create":
                return "https://github.com/johkoenig/nextcloud-webdavbackup/issues/999"
            raise AssertionError(args)

        with mock.patch.object(guidelines_watch, "read_pin", return_value="v1.0.0"), mock.patch.object(
            guidelines_watch, "run_gh", side_effect=fake_gh
        ):
            self.assertEqual(guidelines_watch.main(), 0)
        create_calls = [c for c in calls if c[1] == "create"]
        self.assertEqual(len(create_calls), 1)
        self.assertIn("--type", create_calls[0])
        self.assertIn("Task", create_calls[0])

    def test_main_skips_duplicate_issue(self) -> None:
        """An existing open issue for the version prevents a duplicate."""
        calls = []

        def fake_gh(args: list[str]) -> str:
            calls.append(args)
            if args[0] == "api":
                return "v9.9.9"
            if args[1] == "list":
                return "42"
            raise AssertionError(args)

        with mock.patch.object(guidelines_watch, "read_pin", return_value="v1.0.0"), mock.patch.object(
            guidelines_watch, "run_gh", side_effect=fake_gh
        ):
            self.assertEqual(guidelines_watch.main(), 0)
        self.assertFalse(any(c[1] == "create" for c in calls))

    def test_main_reports_api_failure(self) -> None:
        """An upstream API failure exits with the error code 2."""
        with mock.patch.object(guidelines_watch, "read_pin", return_value="v1.0.0"), mock.patch.object(
            guidelines_watch, "run_gh", side_effect=RuntimeError("boom")
        ):
            self.assertEqual(guidelines_watch.main(), 2)


if __name__ == "__main__":
    unittest.main()
