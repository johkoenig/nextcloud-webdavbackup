# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Contract tests for the productive PHP coverage scope (EG-COD-51)."""

import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


class ProductiveCoverageScopeTests(unittest.TestCase):
    """Keep accompanying code outside the productive coverage denominator."""

    def test_phpunit_includes_only_productive_php_source(self) -> None:
        """PHPUnit includes all of lib and explicitly excludes accompanying paths."""
        document = ET.parse(REPOSITORY_ROOT / "tests" / "phpunit.unit.xml")
        includes = [
            node.text for node in document.findall("./source/include/directory")
        ]
        excludes = {
            node.text for node in document.findall("./source/exclude/directory")
        }
        self.assertEqual(["../lib"], includes)
        self.assertEqual({"../tests", "../.github", "../build", "../vendor"}, excludes)

    def test_pipeline_enforces_the_php_floor(self) -> None:
        """The EG pipeline measures lib and enforces the 80 percent floor."""
        workflow = (
            REPOSITORY_ROOT / ".github" / "workflows" / "eg-pipeline.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("COD-51: productive code coverage meets floor", workflow)
        self.assertIn("php -d pcov.directory=lib vendor/bin/phpunit", workflow)
        self.assertIn("check_coverage_floor.py build/coverage/clover.xml 80", workflow)

    def test_python_accompanying_code_has_no_coverage_floor(self) -> None:
        """Repository-local Python automation is not misclassified as product source."""
        self.assertTrue(
            (
                REPOSITORY_ROOT
                / ".github"
                / "workflows"
                / "tools"
                / "check_coverage_floor.py"
            ).exists()
        )
        self.assertTrue(
            (REPOSITORY_ROOT / "tests" / "pipeline" / "test_check_coverage_floor.py").exists()
        )
        self.assertFalse(
            (
                REPOSITORY_ROOT
                / ".github"
                / "workflows"
                / "tools"
                / "check-coverage-floor.php"
            ).exists()
        )
        requirements = (REPOSITORY_ROOT / "requirements-ci.txt").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("coverage==", requirements)

    def test_adr_defines_the_scope_boundary(self) -> None:
        """The architecture decision records productive and accompanying code scopes."""
        adr = (
            REPOSITORY_ROOT
            / "docs"
            / "adr"
            / "0011-layered-architecture-and-fail-closed-config.md"
        ).read_text(encoding="utf-8")
        normalized_adr = " ".join(adr.split())
        for phrase in (
            "Accompanying code is excluded from productive-code contracts",
            "PHP `lib/` is the complete",
            "productive source scope",
            "Python pipeline assistants use",
            "namespace/package contract",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, normalized_adr)


if __name__ == "__main__":
    unittest.main()
