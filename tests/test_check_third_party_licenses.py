# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Tests for exact third-party license and provenance inventory checks."""

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import support  # noqa: F401
import check_third_party_licenses as tpl


class DeclaredDependenciesTests(unittest.TestCase):
    """Parse exact Python requirement pins."""

    def test_pinned_names_and_versions_extracted(self) -> None:
        """Exact requirement pins retain name and version."""
        dependencies = tpl.declared_dependencies(
            "# comment\n\nmdformat==1.0.0\ncoverage==7.18.0\n"
        )
        self.assertEqual(
            [("mdformat", "1.0.0"), ("coverage", "7.18.0")],
            [(item.name, item.version) for item in dependencies],
        )

    def test_extras_and_markers_stripped(self) -> None:
        """Extras and environment markers do not change package identity."""
        dependencies = tpl.declared_dependencies(
            "package[extra]==1.0 ; python_version > '3'\n"
        )
        self.assertEqual(
            [("package", "1.0")], [(item.name, item.version) for item in dependencies]
        )

    def test_unpinned_requirement_fails(self) -> None:
        """A range or bare requirement is rejected by the inventory reader."""
        with self.assertRaises(ValueError):
            tpl.declared_dependencies("package>=1.0\n")


class ComposerDependenciesTests(unittest.TestCase):
    """Read complete Composer lock metadata."""

    def test_all_sections_include_license_and_source(self) -> None:
        """Production and development packages retain authoritative metadata."""
        lock = {
            "packages": [
                {
                    "name": "example/runtime",
                    "version": "1.0.0",
                    "license": ["MIT"],
                    "source": {"url": "https://example.invalid/runtime.git"},
                }
            ],
            "packages-dev": [
                {
                    "name": "example/dev",
                    "version": "2.0.0",
                    "license": ["BSD-3-Clause"],
                    "source": {"url": "https://example.invalid/dev.git"},
                }
            ],
        }
        dependencies = tpl.composer_dependencies(lock)
        self.assertEqual(2, len(dependencies))
        self.assertEqual("MIT", dependencies[0].license)
        self.assertEqual("https://example.invalid/dev.git", dependencies[1].provenance)

    def test_missing_license_or_source_fails(self) -> None:
        """Incomplete authoritative package metadata fails closed."""
        for package in (
            {
                "name": "example/package",
                "version": "1.0.0",
                "license": [],
                "source": {"url": "https://example.invalid"},
            },
            {
                "name": "example/package",
                "version": "1.0.0",
                "license": ["MIT"],
                "source": {},
            },
        ):
            with self.subTest(package=package):
                with self.assertRaises(ValueError):
                    tpl.composer_dependencies(
                        {"packages": [package], "packages-dev": []}
                    )


class WorkflowDependenciesTests(unittest.TestCase):
    """Extract external sources from workflow and Compose pins."""

    def test_actions_runtimes_tools_images_and_sources_are_found(self) -> None:
        """Every supported external-source form retains its exact pin."""
        text = """
jobs:
  build:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
      - uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0
        with:
          python-version: "3.12.16"
          node-version: "22.24.0"
          php-version: "8.3.16"
          tools: composer:2.11.4
      - run: npx --yes markdownlint-cli2@0.25.0
      - run: pip install --quiet semgrep==1.190.0
      - run: echo image
        image: nextcloud:34-apache@sha256:36d602920e7bea51b323869acfd1ea0293d9813b15496eab8ccbcb5ff21ae441
      - run: curl https://downloads.rclone.org/v1.76.0/rclone.zip
        RCLONE_PINNED_VERSION: '1.76.0'
      - run: echo stable
        server-versions: 'stable34'
"""
        dependencies = {
            (item.name, item.version) for item in tpl.workflow_dependencies(text)
        }
        self.assertIn(
            ("actions/checkout", "3d3c42e5aac5ba805825da76410c181273ba90b1"),
            dependencies,
        )
        self.assertIn(("python", "3.12.16"), dependencies)
        self.assertIn(("node", "22.24.0"), dependencies)
        self.assertIn(("php", "8.3.16"), dependencies)
        self.assertIn(("composer", "2.11.4"), dependencies)
        self.assertIn(("markdownlint-cli2", "0.25.0"), dependencies)
        self.assertIn(("semgrep", "1.190.0"), dependencies)
        self.assertIn(("ubuntu", "24.04"), dependencies)
        self.assertIn(("nextcloud/server", "stable34"), dependencies)
        self.assertIn(("rclone", "1.76.0"), dependencies)
        self.assertTrue(
            any(
                name == "nextcloud:34-apache" and version.startswith("sha256:")
                for name, version in dependencies
            )
        )

    def test_rclone_host_validation_accepts_only_true_subdomains(self) -> None:
        """Exact and subdomain hosts pass; lookalike suffixes do not."""
        for url, expected in (
            ("https://downloads.rclone.org/v1.76.0/rclone.zip", True),
            ("https://mirror.downloads.rclone.org/v1.76.0/rclone.zip", True),
            ("https://downloads.rclone.org.example.invalid/rclone.zip", False),
            ("https://example.invalid/downloads.rclone.org/rclone.zip", False),
            ("https://notdownloads.rclone.org/rclone.zip", False),
        ):
            with self.subTest(url=url):
                self.assertEqual(
                    expected, tpl.has_trusted_rclone_download_host(url)
                )

    def test_trusted_rclone_download_requires_a_version_pin(self) -> None:
        """A trusted download without its exact version fails closed."""
        with self.assertRaisesRegex(ValueError, "RCLONE_PINNED_VERSION"):
            tpl.workflow_dependencies(
                "run: curl https://downloads.rclone.org/v1.76.0/rclone.zip"
            )


class EngineeringGuidelinesDependencyTests(unittest.TestCase):
    """Derive the adapted-source permalink from .eg.yaml."""

    def test_version_and_repository_define_the_source_tag(self) -> None:
        """The consumer config retains its exact version and MIT license."""
        dependency = tpl.engineering_guidelines_dependency(
            {
                "guidelines_version": "3.0.0",
                "guidelines_repository": "https://github.com/johkoenig/engineering-guidelines",
            }
        )
        self.assertEqual("3.0.0", dependency.version)
        self.assertEqual("MIT", dependency.license)
        self.assertEqual(
            "https://github.com/johkoenig/engineering-guidelines/tree/v3.0.0/rules",
            dependency.provenance,
        )

    def test_v_prefixed_version_is_normalized(self) -> None:
        """An optional leading v does not change the dependency identity."""
        dependency = tpl.engineering_guidelines_dependency(
            {
                "guidelines_version": "v3.0.0",
                "guidelines_repository": "https://github.com/johkoenig/engineering-guidelines",
            }
        )
        self.assertEqual("3.0.0", dependency.version)

    def test_missing_or_mutable_source_fails(self) -> None:
        """Incomplete config and non-repository URLs are rejected."""
        for config in (
            {"guidelines_version": "3.0.0"},
            {
                "guidelines_version": "main",
                "guidelines_repository": "https://github.com/johkoenig/engineering-guidelines",
            },
            {
                "guidelines_version": "3.0.0",
                "guidelines_repository": "https://example.invalid/engineering-guidelines",
            },
        ):
            with self.subTest(config=config):
                with self.assertRaises(ValueError):
                    tpl.engineering_guidelines_dependency(config)


class LicenseErrorsTests(unittest.TestCase):
    """Require exact rows with license and provenance metadata."""

    def test_listed_dependency_with_matching_metadata_passes(self) -> None:
        """An exact row with matching license and source passes."""
        text = "| Dependency | Version | License | Provenance |\n| --- | --- | --- | --- |\n| [example](https://example.invalid) | 1.0.0 | MIT | [source](https://example.invalid/repo.git) |\n"
        dependency = tpl.Dependency(
            "example", "1.0.0", "MIT", "https://example.invalid/repo.git"
        )
        self.assertEqual([], tpl.license_errors([dependency], text))

    def test_missing_exact_version_fails(self) -> None:
        """The same package at another version does not satisfy the pin."""
        text = "| example | 1.0.0 | MIT | https://example.invalid |\n"
        errors = tpl.license_errors([tpl.Dependency("example", "1.0.1")], text)
        self.assertTrue(any("exact version" in error for error in errors))

    def test_missing_license_or_provenance_fails(self) -> None:
        """A name-only row is insufficient."""
        for row in (
            "| example | 1.0.0 |  | https://example.invalid |\n",
            "| example | 1.0.0 | MIT |  |\n",
        ):
            with self.subTest(row=row):
                self.assertTrue(
                    tpl.license_errors([tpl.Dependency("example", "1.0.0")], row)
                )

    def test_locked_license_and_source_mismatches_fail(self) -> None:
        """Inventory metadata cannot drift from Composer's lockfile."""
        text = "| example | 1.0.0 | Apache-2.0 | https://example.invalid/other.git |\n"
        dependency = tpl.Dependency(
            "example", "1.0.0", "MIT", "https://example.invalid/repo.git"
        )
        errors = tpl.license_errors([dependency], text)
        self.assertTrue(any("does not match locked" in error for error in errors))
        self.assertTrue(any("provenance" in error for error in errors))

    def test_substring_does_not_count(self) -> None:
        """A similarly named package does not satisfy an exact dependency."""
        text = "| example-extra | 1.0.0 | MIT | https://example.invalid |\n"
        self.assertTrue(tpl.license_errors([tpl.Dependency("example", "1.0.0")], text))


class MainTests(unittest.TestCase):
    """Exercise CLI failure and skip behavior."""

    def test_git_failure_returns_2(self) -> None:
        """A Git failure is an infrastructure error."""
        with patch("subprocess.run") as run:
            run.return_value.returncode = 1
            run.return_value.stderr = "boom"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(2, tpl.main())

    def test_no_dependency_files_skips(self) -> None:
        """No manifests or external pins produces an explicit skip."""
        with patch("subprocess.run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = ""
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(0, tpl.main())
            self.assertIn("SKIP", output.getvalue())


class RepositoryTests(unittest.TestCase):
    """Verify the real repository inventory."""

    def test_repository_dependencies_are_listed(self) -> None:
        """Every current manifest and external-source pin has a complete row."""
        output = io.StringIO()
        with redirect_stdout(output):
            code = tpl.main()
        self.assertEqual(code, 0, output.getvalue())


if __name__ == "__main__":
    unittest.main()
