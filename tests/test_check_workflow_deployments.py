# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Tests for the deployment trigger hygiene check (EG-DEV-11).

Run from the repository root: python3 -m unittest discover -s tests -p 'test_*.py'
"""

import unittest

import support  # noqa: F401  # puts .github/workflows/tools on sys.path
import check_workflow_deployments


class DeploymentErrorsTests(unittest.TestCase):
    """Cover the deployment trigger contract of EG-DEV-11."""

    def test_non_deployment_workflow_is_out_of_scope(self) -> None:
        """Workflows not starting with 'deploy' are never checked."""
        self.assertEqual(check_workflow_deployments.deployment_errors("ci.yml", "on:\n  push:\n    branches: [main]\n"), [])

    def test_release_tag_workflow_is_not_a_deployment(self) -> None:
        """Tag-creation workflows such as release-tag.yml are out of scope."""
        self.assertEqual(check_workflow_deployments.deployment_errors("release-tag.yml", "on:\n  push:\n    branches: [main]\n"), [])

    def test_deployment_with_tag_trigger_only_passes(self) -> None:
        """A deploy workflow triggering only on tags is compliant."""
        content = "on:\n  push:\n    tags:\n      - 'v*'\n"
        self.assertEqual(check_workflow_deployments.deployment_errors("deploy-release.yml", content), [])

    def test_deployment_without_tag_trigger_fails(self) -> None:
        """A deploy workflow without a tag trigger is reported."""
        errors = check_workflow_deployments.deployment_errors("deploy-release.yml", "on:\n  workflow_dispatch:\n")
        self.assertEqual(len(errors), 1)
        self.assertIn("no tag trigger", errors[0])

    def test_deployment_on_branches_fails(self) -> None:
        """A deploy workflow triggering on branches is reported."""
        content = "on:\n  push:\n    tags:\n      - 'v*'\n    branches:\n      - main\n"
        errors = check_workflow_deployments.deployment_errors("deploy-release.yml", content)
        self.assertEqual(len(errors), 1)
        self.assertIn("triggers on branches", errors[0])


if __name__ == "__main__":
    unittest.main()
