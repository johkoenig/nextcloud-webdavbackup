# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Regression tests for workflow command-injection boundaries."""

import unittest
from pathlib import Path


class WorkflowSecurityTests(unittest.TestCase):
    """Verify that pull-request refs cannot enter shell commands directly."""

    def test_branch_name_uses_environment_indirection(self) -> None:
        """The branch-name check receives the ref through an environment variable."""
        workflow_path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "eg-pipeline.yml"
        workflow = workflow_path.read_text(encoding="utf-8")
        self.assertIn(
            '          BRANCH_NAME: ${{ github.head_ref }}\n'
            '        run: python3 .github/workflows/tools/check_branch_name.py "$BRANCH_NAME"',
            workflow,
        )
        self.assertNotIn(
            'run: python3 .github/workflows/tools/check_branch_name.py "${{ github.head_ref }}"',
            workflow,
        )


if __name__ == "__main__":
    unittest.main()
