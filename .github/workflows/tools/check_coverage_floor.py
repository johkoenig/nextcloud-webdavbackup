# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Enforce the blocking Python coverage floor (EG-COD-51).

The EG-COD-51 rule requires at least 80 percent coverage across the entire
codebase. This repository measures coverage per language: PHP production
code in lib/ is checked by check-coverage-floor.php against the PHPUnit
clover report, and the Python pipeline tools in .github/workflows/tools are
checked here with coverage.py (pinned in requirements-ci.txt). Test code
under tests/ is excluded from the measurement so the floor reflects
production tool coverage only.

The gate runs the full Python unittest discovery under coverage, extracts
the total percentage for the tools directory from the JSON report, and
fails when the total drops below the floor.

Usage:
    python3 .github/workflows/tools/check_coverage_floor.py [floor-percent]
"""

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]  # .github/workflows/tools/<file>.py -> repository root
TOOLS_SOURCE = ".github/workflows/tools"
TOOLS_INCLUDE = ".github/workflows/tools/*.py"
DEFAULT_FLOOR = 80.0


def parse_total_percent(report_json: str) -> float:
    """Extract the total percent_covered from a coverage JSON report.

    Args:
        report_json (str): The coverage JSON report text.

    Returns:
        float: The total percentage of covered statements.

    Raises:
        ValueError: When the report lacks a usable totals entry.
    """
    data = json.loads(report_json)
    totals = data.get("totals")
    if not isinstance(totals, dict):
        raise ValueError("coverage JSON report has no totals object")
    percent = totals.get("percent_covered")
    if not isinstance(percent, (int, float)):
        raise ValueError("coverage JSON report totals lack percent_covered")
    return float(percent)


def check_floor(percent: float, floor: float) -> int:
    """Compare the measured coverage against the blocking floor.

    Args:
        percent (float): Measured total coverage percentage.
        floor (float): Minimum acceptable coverage percentage.

    Returns:
        int: 0 when the floor is met, 1 when coverage is below the floor.
    """
    if percent < floor:
        print(f"coverage {percent:.2f}% is below the floor of {floor:.2f}% (EG-COD-51)")
        return 1
    print(f"coverage {percent:.2f}% meets the floor of {floor:.2f}% (EG-COD-51)")
    return 0


def main() -> int:
    """Run coverage over the tool tests and enforce the floor.

    Returns:
        int: 0 when coverage meets the floor, 1 when below the floor,
            2 on scanner or usage failure.
    """
    floor = DEFAULT_FLOOR
    if len(sys.argv) > 2:
        print("Usage: check_coverage_floor.py [floor-percent]")
        return 2
    if len(sys.argv) == 2:
        try:
            floor = float(sys.argv[1])
        except ValueError:
            print(f"ERROR: invalid floor value: {sys.argv[1]} (EG-COD-51)")
            return 2
    if importlib.util.find_spec("coverage") is None:
        print("ERROR: coverage is not installed; install the pinned CI toolchain (requirements-ci.txt) (EG-COD-51)")
        return 2
    tools_dir = REPO_ROOT / ".github" / "workflows" / "tools"
    if not tools_dir.is_dir() or not any(tools_dir.glob("*.py")):
        print("SKIP: no pipeline tools found (EG-COD-51).")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        data_file = str(Path(tmp) / ".coverage")
        report_file = str(Path(tmp) / "coverage.json")
        run_result = subprocess.run(
            [
                sys.executable, "-m", "coverage", "run",
                "--data-file", data_file,
                "--source", TOOLS_SOURCE,
                "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py",
            ],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
        )
        if run_result.returncode != 0:
            output = (run_result.stdout + run_result.stderr).strip()
            if output:
                print(output)
            print(f"ERROR: coverage run failed (exit {run_result.returncode}) (EG-COD-51)")
            return 2
        json_result = subprocess.run(
            [
                sys.executable, "-m", "coverage", "json",
                "--data-file", data_file,
                "--include", TOOLS_INCLUDE,
                "-o", report_file,
            ],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
        )
        if json_result.returncode != 0:
            output = (json_result.stdout + json_result.stderr).strip()
            if output:
                print(output)
            print(f"ERROR: coverage json failed (exit {json_result.returncode}) (EG-COD-51)")
            return 2
        report_json = Path(report_file).read_text(encoding="utf-8")
    try:
        percent = parse_total_percent(report_json)
    except (json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: cannot parse coverage report: {exc} (EG-COD-51)")
        return 2
    return check_floor(percent, floor)


if __name__ == "__main__":
    sys.exit(main())
