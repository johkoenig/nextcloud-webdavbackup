# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Tests for .github/workflows/tools/check_coverage_floor.py (EG-COD-51). Synthetic data only."""

import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import check_coverage_floor as coverage_gate


def completed(returncode: int, stdout: str = "") -> subprocess.CompletedProcess[str]:
    """Build a finished process result for scanner mocks.

    Args:
        returncode (int): Exit code the mock scanner reports.
        stdout (str): Output the mock scanner prints.

    Returns:
        subprocess.CompletedProcess[str]: The mocked process result.
    """
    return subprocess.CompletedProcess(["scanner"], returncode, stdout=stdout, stderr="")


def make_report(percent: float) -> str:
    """Build a synthetic coverage JSON report with the given total.

    Args:
        percent (float): Total percent_covered value for the report.

    Returns:
        str: Serialized coverage JSON report text.
    """
    return json.dumps({"totals": {"percent_covered": percent}})


class ParseTotalPercentTests(unittest.TestCase):
    """The JSON report parser extracts the total coverage percentage."""

    def test_valid_report_returns_percent(self) -> None:
        self.assertEqual(87.5, coverage_gate.parse_total_percent(make_report(87.5)))

    def test_integer_percent_returns_float(self) -> None:
        self.assertEqual(80.0, coverage_gate.parse_total_percent(make_report(80)))

    def test_missing_totals_raises(self) -> None:
        with self.assertRaises(ValueError):
            coverage_gate.parse_total_percent(json.dumps({"files": {}}))

    def test_missing_percent_covered_raises(self) -> None:
        with self.assertRaises(ValueError):
            coverage_gate.parse_total_percent(json.dumps({"totals": {"covered_lines": 10}}))

    def test_invalid_json_raises(self) -> None:
        with self.assertRaises(json.JSONDecodeError):
            coverage_gate.parse_total_percent("not json")


class CheckFloorTests(unittest.TestCase):
    """The floor comparison maps coverage values to gate exit codes."""

    def test_above_floor_passes(self) -> None:
        with redirect_stdout(io.StringIO()):
            self.assertEqual(0, coverage_gate.check_floor(87.0, 80.0))

    def test_at_floor_passes(self) -> None:
        with redirect_stdout(io.StringIO()):
            self.assertEqual(0, coverage_gate.check_floor(80.0, 80.0))

    def test_below_floor_fails(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(1, coverage_gate.check_floor(79.9, 80.0))
        self.assertIn("below the floor", output.getvalue())


class MainTests(unittest.TestCase):
    """The CLI maps scanner results to gate exit codes."""

    def run_main(
        self,
        root: Path,
        argv: list[str],
        run_returncode: int = 0,
        json_returncode: int = 0,
        report: str = "",
        coverage_installed: bool = True,
    ) -> int:
        """Run main() against a fake repository with mocked scanners.

        Args:
            root (Path): Fake repository root containing the tools directory.
            argv (list[str]): Command-line arguments for main().
            run_returncode (int): Exit code the mocked coverage run reports.
            json_returncode (int): Exit code the mocked coverage json reports.
            report (str): Coverage JSON report text written for the json step.
            coverage_installed (bool): Whether the coverage module is importable.

        Returns:
            int: The exit code of main().
        """
        tools = root / ".github" / "workflows" / "tools"
        tools.mkdir(parents=True, exist_ok=True)
        (tools / "example.py").write_text("x = 1\n", encoding="utf-8")

        def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            """Mock coverage run and json subcommands.

            Args:
                command (list[str]): Subprocess command line.
                **kwargs (object): Further subprocess.run arguments (unused).

            Returns:
                subprocess.CompletedProcess[str]: The mocked process result.
            """
            if "json" in command:
                if json_returncode == 0:
                    report_path = Path(command[command.index("-o") + 1])
                    report_path.write_text(report, encoding="utf-8")
                return completed(json_returncode)
            return completed(run_returncode)

        find_spec = (lambda name: object()) if coverage_installed else (lambda name: None)
        with (
            patch.object(coverage_gate, "REPO_ROOT", root),
            patch.object(sys, "argv", ["check_coverage_floor.py", *argv]),
            patch.object(subprocess, "run", side_effect=fake_run),
            patch.object(importlib.util, "find_spec", side_effect=find_spec),
        ):
            with redirect_stdout(io.StringIO()):
                return coverage_gate.main()

    def test_clean_run_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(0, self.run_main(Path(tmp), [], report=make_report(87.0)))

    def test_below_floor_returns_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(1, self.run_main(Path(tmp), [], report=make_report(79.0)))

    def test_custom_floor_argument(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(1, self.run_main(Path(tmp), ["90"], report=make_report(87.0)))

    def test_invalid_floor_returns_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(2, self.run_main(Path(tmp), ["not-a-number"], report=make_report(87.0)))

    def test_too_many_arguments_returns_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(2, self.run_main(Path(tmp), ["80", "extra"], report=make_report(87.0)))

    def test_missing_coverage_returns_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(2, self.run_main(Path(tmp), [], coverage_installed=False))

    def test_coverage_run_failure_returns_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(2, self.run_main(Path(tmp), [], run_returncode=1))

    def test_coverage_json_failure_returns_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(2, self.run_main(Path(tmp), [], json_returncode=1))

    def test_unparseable_report_returns_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(2, self.run_main(Path(tmp), [], report="not json"))

    def test_no_tools_skips(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch.object(coverage_gate, "REPO_ROOT", Path(tmp)),
                patch.object(sys, "argv", ["check_coverage_floor.py"]),
                patch.object(importlib.util, "find_spec", return_value=object()),
            ):
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(0, coverage_gate.main())


if __name__ == "__main__":
    unittest.main()
