# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Tests for the workflow hygiene checks (EG-CI-03, EG-CI-06)."""

import unittest

import check_workflow_hygiene

CHECKOUT_OK = """permissions:
  contents: read
jobs:
  build:
    steps:
      - uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803 # v6
        with:
          persist-credentials: false
"""


class PermissionTests(unittest.TestCase):
    """Exercise the EG-CI-03 permission checks."""

    def test_compliant_workflow_passes(self) -> None:
        """Permissions block and persist-credentials false are accepted."""
        self.assertEqual([], check_workflow_hygiene.permissions_errors(CHECKOUT_OK))

    def test_missing_permissions_block_fails(self) -> None:
        """A workflow without a permissions block is reported."""
        content = CHECKOUT_OK.replace("permissions:\n  contents: read\n", "")
        errors = check_workflow_hygiene.permissions_errors(content)
        self.assertTrue(any("permissions" in error for error in errors))

    def test_checkout_without_persist_credentials_fails(self) -> None:
        """A checkout step without persist-credentials: false is reported."""
        content = CHECKOUT_OK.replace("          persist-credentials: false\n", "")
        errors = check_workflow_hygiene.permissions_errors(content)
        self.assertTrue(any("persist-credentials" in error for error in errors))


class DeploymentTests(unittest.TestCase):
    """Exercise the EG-CI-06 deployment trigger checks."""

    def test_non_deployment_workflow_is_exempt(self) -> None:
        """Workflows not named deploy* are out of scope (e.g. release-tag.yml)."""
        self.assertEqual([], check_workflow_hygiene.deployment_errors("release-tag.yml", "on:\n  push:\n    branches: [main]\n"))

    def test_deploy_workflow_with_branches_fails(self) -> None:
        """A deploy workflow triggering on branches is reported."""
        errors = check_workflow_hygiene.deployment_errors("deploy-prod.yml", "on:\n  push:\n    branches: [main]\n")
        self.assertTrue(any("branches" in error for error in errors))

    def test_deploy_workflow_with_tags_passes(self) -> None:
        """A deploy workflow triggering only on tags is accepted."""
        content = "on:\n  push:\n    tags:\n      - 'v*'\n"
        self.assertEqual([], check_workflow_hygiene.deployment_errors("deploy-prod.yml", content))

    def test_deploy_workflow_without_tags_fails(self) -> None:
        """A deploy workflow without any tag trigger is reported."""
        errors = check_workflow_hygiene.deployment_errors("deploy-prod.yml", "on:\n  workflow_dispatch:\n")
        self.assertTrue(any("tag trigger" in error for error in errors))


class RepositoryTests(unittest.TestCase):
    """The repository's own workflows satisfy both hygiene rules."""

    def test_repository_workflows_pass(self) -> None:
        """Root workflows declare permissions and pin checkout credentials."""
        for path in check_workflow_hygiene.workflow_files():
            with open(path, encoding="utf-8") as workflow_file:
                content = workflow_file.read()
            self.assertEqual([], check_workflow_hygiene.permissions_errors(content), path)
            name = path.replace("\\", "/").rsplit("/", 1)[-1]
            self.assertEqual([], check_workflow_hygiene.deployment_errors(name, content), path)


if __name__ == "__main__":
    unittest.main()
