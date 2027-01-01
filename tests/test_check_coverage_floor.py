# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Tests for the PHPUnit Clover coverage-floor helper (EG-COD-51)."""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import support  # noqa: F401
import check_coverage_floor as coverage


class CoverageFloorTests(unittest.TestCase):
    """The helper enforces valid Clover metrics and the configured floor."""

    def setUp(self) -> None:
        """Create a temporary directory for synthetic Clover reports."""
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.report = Path(self.temporary_directory.name) / "clover.xml"

    def write_report(self, statements: str, covered: str) -> None:
        """Write a synthetic report with project statement metrics.

        Args:
            statements (str): Raw coverable statement metric.
            covered (str): Raw covered statement metric.
        """
        self.report.write_text(
            "<?xml version=\"1.0\"?><coverage><project>"
            f"<metrics statements=\"{statements}\" coveredstatements=\"{covered}\"/>"
            "</project></coverage>",
            encoding="utf-8",
        )

    def run_main(self, *arguments: str) -> int:
        """Run the CLI with captured output.

        Args:
            *arguments (str): Command-line arguments without the executable name.

        Returns:
            int: Command exit status.
        """
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return coverage.main(list(arguments))

    def test_coverage_above_floor_passes(self) -> None:
        """Coverage above the floor exits successfully."""
        self.write_report("100", "90")
        self.assertEqual(0, self.run_main(str(self.report), "80"))

    def test_coverage_at_exact_floor_passes(self) -> None:
        """Coverage equal to the floor exits successfully."""
        self.write_report("100", "80")
        self.assertEqual(0, self.run_main(str(self.report), "80"))

    def test_coverage_below_floor_fails(self) -> None:
        """Coverage below the floor returns the gate-failure status."""
        self.write_report("100", "79")
        self.assertEqual(1, self.run_main(str(self.report), "80"))

    def test_malformed_xml_is_a_report_error(self) -> None:
        """Malformed XML returns the usage-or-data error status."""
        self.report.write_text("<coverage>", encoding="utf-8")
        self.assertEqual(2, self.run_main(str(self.report), "80"))

    def test_missing_project_metrics_are_a_report_error(self) -> None:
        """A report without project metrics is rejected."""
        self.report.write_text("<coverage><project/></coverage>", encoding="utf-8")
        self.assertEqual(2, self.run_main(str(self.report), "80"))

    def test_incomplete_project_metrics_are_a_report_error(self) -> None:
        """A report missing either statement metric is rejected."""
        self.report.write_text(
            "<coverage><project><metrics statements=\"100\"/></project></coverage>",
            encoding="utf-8",
        )
        self.assertEqual(2, self.run_main(str(self.report), "80"))

    def test_zero_statements_fail_the_gate(self) -> None:
        """An empty productive scope cannot satisfy the coverage gate."""
        self.write_report("0", "0")
        self.assertEqual(1, self.run_main(str(self.report), "80"))

    def test_inconsistent_metrics_are_a_report_error(self) -> None:
        """Covered statements cannot exceed coverable statements."""
        self.write_report("10", "11")
        self.assertEqual(2, self.run_main(str(self.report), "80"))

    def test_invalid_floors_are_rejected(self) -> None:
        """Non-numeric, non-finite, and out-of-range floors are rejected."""
        self.write_report("100", "100")
        for floor in ("invalid", "-0.1", "100.1", "nan", "inf"):
            with self.subTest(floor=floor):
                self.assertEqual(2, self.run_main(str(self.report), floor))

    def test_cli_argument_errors_are_rejected(self) -> None:
        """Missing and excess positional arguments return status 2."""
        self.assertEqual(2, self.run_main())
        self.assertEqual(2, self.run_main(str(self.report), "80", "extra"))

    def test_missing_report_is_a_report_error(self) -> None:
        """An unreadable report path returns status 2."""
        self.assertEqual(2, self.run_main(str(self.report), "80"))


if __name__ == "__main__":
    unittest.main()
