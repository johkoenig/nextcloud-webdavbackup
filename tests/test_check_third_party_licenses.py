# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Tests for .github/workflows/tools/check_third_party_licenses.py (EG-LAW-21).

Adapted from the EG template's test_check_third_party_licenses.py (MIT).
The requirements and composer parsing test cases are retained; the license
matching tests now use structured Package/License/Provenance tables and
include negative controls for name-only prose, missing license, missing
provenance, and substring collisions.
"""

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import check_third_party_licenses as tpl

HEADER = "| Package | License | Provenance |\n| --- | --- | --- |\n"


def table(*rows: str) -> str:
    """Build a structured license table with the standard header.

    Args:
        *rows (str): Data row contents without surrounding pipes.

    Returns:
        str: A Markdown table with Package/License/Provenance header.
    """
    return HEADER + "".join(f"| {row} |\n" for row in rows)


class DeclaredDependenciesTests(unittest.TestCase):
    """Requirements parsing extracts package names."""

    def test_pinned_names_extracted(self) -> None:
        text = "# comment\n\nmdformat==1.0.0\ncoverage==7.18.0\n"
        self.assertEqual(["mdformat", "coverage"], tpl.declared_dependencies(text))

    def test_extras_and_markers_stripped(self) -> None:
        text = "package[extra]==1.0 ; python_version > '3'\n"
        self.assertEqual(["package"], tpl.declared_dependencies(text))

    def test_empty_and_comments_ignored(self) -> None:
        self.assertEqual([], tpl.declared_dependencies("# only a comment\n\n"))


class DeclaredDependenciesComposerTests(unittest.TestCase):
    """Composer manifest parsing extracts direct package names."""

    def test_require_and_require_dev_extracted(self) -> None:
        text = (
            '{"require": {"php": ">=8.3", "ext-dom": "*", "vendor/package": "^1.0"},'
            ' "require-dev": {"dev/tool": "^2.0", "another/package": "~3.1"}}'
        )
        self.assertEqual(
            ["vendor/package", "dev/tool", "another/package"],
            tpl.declared_dependencies_composer(text),
        )

    def test_platform_packages_excluded(self) -> None:
        text = '{"require": {"php": ">=8.3", "ext-dom": "*", "ext-json": "*", "lib-curl": "*", "real/pkg": "1.0"}}'
        self.assertEqual(["real/pkg"], tpl.declared_dependencies_composer(text))

    def test_missing_sections_yield_empty(self) -> None:
        self.assertEqual([], tpl.declared_dependencies_composer("{}"))

    def test_invalid_json_raises(self) -> None:
        with self.assertRaises(ValueError):
            tpl.declared_dependencies_composer("not json")

    def test_non_object_raises(self) -> None:
        with self.assertRaises(ValueError):
            tpl.declared_dependencies_composer('["array"]')

    def test_non_object_section_raises(self) -> None:
        with self.assertRaises(ValueError):
            tpl.declared_dependencies_composer('{"require": ["not-an-object"]}')


class ParseLicenseEntriesTests(unittest.TestCase):
    """Structured table parsing extracts package/license/provenance entries."""

    def test_standard_table_parsed(self) -> None:
        text = table("mdformat | MIT | [PyPI](https://pypi.org/project/mdformat/)")
        entries = tpl.parse_license_entries(text)
        self.assertIn("mdformat", entries)
        license_text, provenance = entries["mdformat"]
        self.assertEqual("MIT", license_text)
        self.assertIn("https://pypi.org/project/mdformat/", provenance)

    def test_linked_package_name_parsed(self) -> None:
        text = table("[mdformat](https://pypi.org/project/mdformat/) | MIT | [PyPI](https://pypi.org/project/mdformat/)")
        entries = tpl.parse_license_entries(text)
        self.assertIn("mdformat", entries)

    def test_prose_not_parsed(self) -> None:
        text = "coverage is used by the project for measurement.\n"
        self.assertEqual({}, tpl.parse_license_entries(text))

    def test_table_without_provenance_column_ignored(self) -> None:
        text = "| Package | License |\n| --- | --- |\n| mdformat | MIT |\n"
        self.assertEqual({}, tpl.parse_license_entries(text))

    def test_case_insensitive_headers(self) -> None:
        text = "| package | license | provenance |\n| --- | --- | --- |\n| mdformat | MIT | https://pypi.org/project/mdformat/ |\n"
        entries = tpl.parse_license_entries(text)
        self.assertIn("mdformat", entries)


class LicenseErrorsTests(unittest.TestCase):
    """Dependency names need structured license and provenance evidence."""

    def test_structured_entry_passes(self) -> None:
        text = table("mdformat | MIT | [PyPI](https://pypi.org/project/mdformat/)")
        self.assertEqual([], tpl.license_errors(["mdformat"], text))

    def test_raw_url_provenance_passes(self) -> None:
        text = table("mdformat | MIT | https://pypi.org/project/mdformat/")
        self.assertEqual([], tpl.license_errors(["mdformat"], text))

    def test_case_insensitive_package_match(self) -> None:
        text = table("Markdown-it-py | MIT | https://example.com/parser")
        self.assertEqual([], tpl.license_errors(["markdown-it-py"], text))

    def test_composer_package_name_passes(self) -> None:
        text = table("sabre/dav | BSD-3-Clause | [Packagist](https://packagist.org/packages/sabre/dav)")
        self.assertEqual([], tpl.license_errors(["sabre/dav"], text))

    def test_name_only_prose_fails(self) -> None:
        """Regression: a bare prose mention previously satisfied the check."""
        text = "coverage is used by the project for code measurement.\n"
        errors = tpl.license_errors(["coverage"], text)
        self.assertTrue(any("coverage" in error for error in errors))

    def test_missing_dependency_fails(self) -> None:
        text = table("mdformat | MIT | https://pypi.org/project/mdformat/")
        errors = tpl.license_errors(["coverage"], text)
        self.assertTrue(any("coverage" in error for error in errors))

    def test_missing_license_fails(self) -> None:
        text = table("mdformat |  | [PyPI](https://pypi.org/project/mdformat/)")
        errors = tpl.license_errors(["mdformat"], text)
        self.assertTrue(any("empty license" in error for error in errors))

    def test_missing_provenance_fails(self) -> None:
        text = table("mdformat | MIT | PyPI")
        errors = tpl.license_errors(["mdformat"], text)
        self.assertTrue(any("provenance" in error for error in errors))

    def test_provenance_without_url_fails(self) -> None:
        text = table("mdformat | MIT | see the website")
        errors = tpl.license_errors(["mdformat"], text)
        self.assertTrue(any("provenance" in error for error in errors))

    def test_substring_collision_fails(self) -> None:
        """mdformat-gfm listed does not satisfy a mdformat requirement."""
        text = table("mdformat-gfm | MIT | [PyPI](https://pypi.org/project/mdformat-gfm/)")
        errors = tpl.license_errors(["mdformat"], text)
        self.assertTrue(any("mdformat" in error for error in errors))

    def test_license_only_row_fails(self) -> None:
        """A row naming the package and license but no provenance URL fails."""
        text = table("mdformat | MIT | n/a")
        errors = tpl.license_errors(["mdformat"], text)
        self.assertTrue(any("provenance" in error for error in errors))

    def test_provenance_only_row_fails(self) -> None:
        """A row naming the package and URL but no license fails."""
        text = table("mdformat |  | [PyPI](https://pypi.org/project/mdformat/)")
        errors = tpl.license_errors(["mdformat"], text)
        self.assertTrue(any("license" in error for error in errors))


class MainTests(unittest.TestCase):
    """The CLI scans manifest files against the licenses document."""

    def test_git_failure_returns_2(self) -> None:
        with patch("subprocess.run") as run:
            run.return_value.returncode = 1
            run.return_value.stderr = "boom"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(2, tpl.main())

    def test_no_manifest_files_skips(self) -> None:
        with patch("subprocess.run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = ""
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(0, tpl.main())
            self.assertIn("SKIP", output.getvalue())


class RepositoryTests(unittest.TestCase):
    """The real repository lists all its declared dependencies (EG-LAW-21)."""

    def test_repository_dependencies_are_listed(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            code = tpl.main()
        self.assertEqual(code, 0, output.getvalue())


if __name__ == "__main__":
    unittest.main()
