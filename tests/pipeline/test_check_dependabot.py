# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Optional tests for the Dependabot contract gate."""

import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
import yaml

import check_dependabot

REPO_ROOT = Path(__file__).resolve().parents[2]

VALID = """\
version: 2
updates:
  - package-ecosystem: pip
    directory: /
    schedule:
      interval: weekly
    groups:
      minor-and-patch:
        update-types: [minor, patch]
  - package-ecosystem: github-actions
    directory: /
    schedule:
      interval: daily
    groups:
      minor-and-patch:
        update-types: [minor, patch]
  - package-ecosystem: composer
    directory: /
    schedule:
      interval: weekly
    groups:
      minor-and-patch:
        update-types: [minor, patch]
"""


class DependabotContractTests(unittest.TestCase):
    """The configuration is derived from manifests and fails closed."""

    def errors(self, root: Path) -> list[str]:
        """Load and validate a repository's Dependabot configuration.

        Args:
            root (Path): Repository root containing the configuration and manifests.

        Returns:
            list[str]: Configuration contract findings.
        """
        path = root / ".github" / "dependabot.yml"
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        return check_dependabot.dependabot_errors(
            document, check_dependabot.required_ecosystems(root)
        )

    def test_real_configuration_passes(self) -> None:
        """The checked-in Dependabot configuration passes."""
        self.assertEqual([], self.errors(REPO_ROOT))

    def write_config(self, root: Path, content: str) -> None:
        """Write a candidate configuration below a temporary repository.

        Args:
            root (Path): Temporary repository root.
            content (str): Dependabot YAML document.
        """
        target = root / ".github" / "dependabot.yml"
        target.parent.mkdir(parents=True)
        target.write_text(content, encoding="utf-8")
        (root / "requirements.txt").write_text("PyYAML==6.0.2\n", encoding="utf-8")
        (root / "composer.json").write_text("{}\n", encoding="utf-8")
        (root / ".github" / "workflows").mkdir(exist_ok=True)
        (root / ".github" / "workflows" / "ci.yml").write_text("name: CI\n", encoding="utf-8")

    def test_missing_ecosystem_fails(self) -> None:
        """A missing Composer ecosystem is reported."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_config(root, VALID.replace("  - package-ecosystem: composer\n    directory: /\n    schedule:\n      interval: weekly\n    groups:\n      minor-and-patch:\n        update-types: [minor, patch]\n", ""))
            errors = self.errors(root)
        self.assertTrue(any("composer" in error for error in errors))

    def test_missing_npm_ecosystem_fails(self) -> None:
        """A missing npm ecosystem is reported when package.json exists."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_config(root, VALID)
            (root / "package.json").write_text("{}\n", encoding="utf-8")
            errors = self.errors(root)
        self.assertTrue(any("npm" in error for error in errors))

    def test_major_inside_minor_patch_group_fails(self) -> None:
        """Major updates may not be hidden in the minor/patch group."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_config(root, VALID.replace("update-types: [minor, patch]", "update-types: [major, minor, patch]"))
            errors = self.errors(root)
        self.assertTrue(any("major" in error for error in errors))

    def test_monthly_schedule_fails(self) -> None:
        """A monthly schedule violates the daily/weekly policy."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_config(root, VALID.replace("interval: weekly", "interval: monthly"))
            errors = self.errors(root)
        self.assertTrue(any("daily or weekly" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
