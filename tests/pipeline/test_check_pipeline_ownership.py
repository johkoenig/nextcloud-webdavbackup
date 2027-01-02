# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Optional tests for exclusive EG pipeline rule ownership."""

import copy
import unittest
from pathlib import Path
from typing import Any

import support  # noqa: F401
import check_pipeline_ownership as ownership

REPO_ROOT = Path(__file__).resolve().parents[2]
PIPELINE = ".github/workflows/eg-pipeline.yml"


class PipelineOwnershipTests(unittest.TestCase):
    """The ownership matrix rejects missing and duplicate rule owners."""

    def workflow_documents(self) -> dict[str, Any]:
        """Load independent copies of all EG workflow documents.

        Returns:
            dict[str, Any]: Parsed workflow documents keyed by relative path.
        """
        return copy.deepcopy(ownership.load_documents(REPO_ROOT))

    def test_real_documents_pass(self) -> None:
        """The checked-in workflows have complete exclusive ownership."""
        self.assertEqual([], ownership.ownership_errors(self.workflow_documents()))

    def test_duplicate_cod_20_fails(self) -> None:
        """Adding COD-20 to a second job is rejected."""
        documents = self.workflow_documents()
        semgrep = documents[PIPELINE]["jobs"]["semgrep"]
        semgrep["name"] = f"{semgrep['name']} (EG-COD-20)"
        errors = ownership.ownership_errors(documents)
        self.assertTrue(any("COD-20" in error and "expected owners" in error for error in errors))

    def test_missing_coverage_owner_fails(self) -> None:
        """Removing the coverage job leaves COD-51 without an owner."""
        documents = self.workflow_documents()
        coverage = documents[PIPELINE]["jobs"]["coverage"]
        coverage["name"] = str(coverage["name"]).replace("COD-51", "COD-99")
        errors = ownership.ownership_errors(documents)
        self.assertTrue(any("COD-51" in error for error in errors))
        self.assertTrue(any("COD-99" in error for error in errors))


class AggregateMembershipTests(unittest.TestCase):
    """The existing pipeline gate rejects incomplete aggregate membership."""

    def aggregate_documents(self) -> dict[str, Any]:
        """Load independent copies of all repository workflow documents.

        Returns:
            dict[str, Any]: Parsed workflow documents keyed by relative path.
        """
        return copy.deepcopy(ownership.load_aggregate_documents(REPO_ROOT))

    def test_real_documents_pass(self) -> None:
        """Every checked-in multi-job workflow has a complete aggregate."""
        self.assertEqual([], ownership.aggregate_membership_errors(self.aggregate_documents()))

    def test_synthetic_untracked_suite_job_fails(self) -> None:
        """A suite job omitted from aggregate needs is rejected."""
        documents = self.aggregate_documents()
        documents[".github/workflows/nextcloud.yml"]["jobs"]["e2e-playwright"] = {
            "name": "e2e-playwright",
            "runs-on": "ubuntu-24.04",
        }
        errors = ownership.aggregate_membership_errors(documents)
        self.assertTrue(any("e2e-playwright" in error and "missing" in error for error in errors))

    def test_synthetic_missing_needs_block_fails(self) -> None:
        """An aggregate without a needs block cannot hide required suites."""
        documents = self.aggregate_documents()
        del documents[".github/workflows/nextcloud.yml"]["jobs"]["nextcloud"]["needs"]
        errors = ownership.aggregate_membership_errors(documents)
        self.assertTrue(any("nextcloud" in error and "missing" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
