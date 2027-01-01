# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Optional tests for the repository document gates."""

import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
import check_repository_contracts as contracts

REPO_ROOT = Path(__file__).resolve().parents[2]


class RepositoryContractTests(unittest.TestCase):
    """Each document contract accepts the real repository and fails closed."""

    def test_real_repository_passes_every_contract(self) -> None:
        """All four document contracts pass on the current repository."""
        for name, (_, check) in contracts.CONTRACTS.items():
            with self.subTest(contract=name):
                self.assertEqual([], check(REPO_ROOT))

    def test_missing_templates_fail(self) -> None:
        """An empty repository has no issue or pull request templates."""
        with tempfile.TemporaryDirectory() as directory:
            errors = contracts.template_errors(Path(directory))
        self.assertTrue(any("ISSUE_TEMPLATE" in error for error in errors))
        self.assertTrue(any("PULL_REQUEST_TEMPLATE" in error for error in errors))

    def test_missing_audience_documents_fail(self) -> None:
        """An empty repository lacks every authoritative audience document."""
        with tempfile.TemporaryDirectory() as directory:
            errors = contracts.audience_document_errors(Path(directory))
        self.assertEqual(4, len(errors))

    def test_license_reference_is_not_full_license_text(self) -> None:
        """A short license label does not satisfy the full-text contract."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "LICENSE").write_text("MIT\n", encoding="utf-8")
            errors = contracts.license_errors(root)
        self.assertTrue(errors)

    def test_public_issue_tracker_is_not_confidential_reporting(self) -> None:
        """A public issue tracker does not satisfy the security contract."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "SECURITY.md").write_text("Open a public issue.\n", encoding="utf-8")
            errors = contracts.security_errors(root)
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()
