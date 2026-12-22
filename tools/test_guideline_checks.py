# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the executable guideline checks (EG-GIT-12, EG-GIT-16, EG-GIT-17, EG-GIT-21).

Run from the repository root: python3 -m unittest discover -s tools -p 'test_*.py'
"""

import unittest

import check_ai_attribution
import check_branch_name
import check_issue_metadata
import check_pr_reference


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
    """Cover the EG-GIT-21 authorship variants and their violations."""

    human = ("Johannes König", "dev@johkoenig.de")
    ai_tool = ("Mistral Vibe", "vibe@mistral.ai")

    def test_human_author_without_ai_is_valid(self) -> None:
        """A purely human commit needs no trailers."""
        self.assertEqual(check_ai_attribution.evaluate_commit(*self.human, "fix(core): change thing\n\nBody.\n"), [])

    def test_human_author_with_ai_coauthor_and_model_line_is_valid(self) -> None:
        """Variant 1: human Author, AI tool Co-Author plus AI model line."""
        message = "feat(dav): add endpoint\n\nBody.\n\nCo-Authored-By: Mistral Vibe <vibe@mistral.ai>\nAI: mistral-large-4-0\n"
        self.assertEqual(check_ai_attribution.evaluate_commit(*self.human, message), [])

    def test_ai_author_with_human_coauthor_and_model_line_is_valid(self) -> None:
        """Variant 2: AI tool Author, human Co-Author plus AI model line."""
        message = "feat(dav): add endpoint\n\nBody.\n\nCo-Authored-By: Johannes König <dev@johkoenig.de>\nAI: mistral-large-4-0\n"
        self.assertEqual(check_ai_attribution.evaluate_commit(*self.ai_tool, message), [])

    def test_ai_coauthor_without_model_line_fails(self) -> None:
        """An AI Co-Author without the AI model line is a violation."""
        message = "feat(dav): add endpoint\n\nCo-Authored-By: Mistral Vibe <vibe@mistral.ai>\n"
        self.assertEqual(len(check_ai_attribution.evaluate_commit(*self.human, message)), 1)

    def test_ai_author_without_model_line_fails(self) -> None:
        """An AI Author without the AI model line is a violation."""
        message = "feat(dav): add endpoint\n\nCo-Authored-By: Johannes König <dev@johkoenig.de>\n"
        self.assertEqual(len(check_ai_attribution.evaluate_commit(*self.ai_tool, message)), 1)

    def test_ai_author_without_coauthor_fails(self) -> None:
        """An AI Author without any Co-Authored-By trailer is a violation."""
        message = "feat(dav): add endpoint\n\nAI: mistral-large-4-0\n"
        self.assertEqual(len(check_ai_attribution.evaluate_commit(*self.ai_tool, message)), 1)

    def test_model_line_without_ai_tool_fails(self) -> None:
        """An AI model line without an AI tool as Author or Co-Author is a violation."""
        message = "feat(dav): add endpoint\n\nAI: mistral-large-4-0\n"
        self.assertEqual(len(check_ai_attribution.evaluate_commit(*self.human, message)), 1)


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
        """Pull requests are validated against type labels only."""
        self.assertEqual(check_issue_metadata.validate_labels({"labels": [{"name": "enhancement"}]}), [])
        self.assertEqual(len(check_issue_metadata.validate_labels({"labels": []})), 1)


if __name__ == "__main__":
    unittest.main()
