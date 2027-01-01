# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Check a PHPUnit Clover XML report against a coverage floor (EG-COD-51).

Usage:
    python3 .github/workflows/tools/check_coverage_floor.py <clover.xml> [floor-percent]
"""

import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def parse_floor(value: str) -> float:
    """Parse a finite coverage floor between zero and 100 percent.

    Args:
        value (str): Command-line floor value.

    Returns:
        float: Validated coverage floor.

    Raises:
        ValueError: When the value is not finite or lies outside 0 through 100.
    """
    try:
        floor = float(value)
    except ValueError:
        raise ValueError(f"invalid coverage floor: {value}") from None
    if not math.isfinite(floor) or not 0 <= floor <= 100:
        raise ValueError(f"invalid coverage floor: {value}")
    return floor


def read_statement_metrics(path: Path) -> tuple[int, int]:
    """Read coverable and covered statement counts from a Clover report.

    Args:
        path (Path): Clover XML report produced by PHPUnit.

    Returns:
        tuple[int, int]: Coverable statement count and covered statement count.

    Raises:
        ValueError: When the report is unreadable, malformed, or has invalid metrics.
    """
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as error:
        raise ValueError(f"cannot parse Clover report {path}: {error}") from error
    project = root.find("project")
    metrics = project.find("metrics") if project is not None else None
    if metrics is None:
        raise ValueError(f"Clover report {path} has no project metrics")
    raw_statements = metrics.get("statements")
    raw_covered = metrics.get("coveredstatements")
    if raw_statements is None or raw_covered is None:
        raise ValueError(f"Clover report {path} has incomplete project metrics")
    try:
        statements = int(raw_statements)
        covered = int(raw_covered)
    except ValueError:
        raise ValueError(f"Clover report {path} has non-integer project metrics") from None
    if statements < 0 or covered < 0 or covered > statements:
        raise ValueError(f"Clover report {path} has inconsistent project metrics")
    return statements, covered


def main(argv: list[str] | None = None) -> int:
    """Run the Clover coverage-floor command.

    Args:
        argv (list[str] | None): Arguments without the executable name; defaults to sys.argv.

    Returns:
        int: 0 at or above the floor, 1 below it or without statements, 2 on usage or report errors.
    """
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) not in (1, 2):
        print(
            "usage: python3 .github/workflows/tools/check_coverage_floor.py "
            "<clover.xml> [floor-percent]",
            file=sys.stderr,
        )
        return 2
    try:
        floor = parse_floor(arguments[1] if len(arguments) == 2 else "80")
        statements, covered = read_statement_metrics(Path(arguments[0]))
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    if statements == 0:
        print(f"ERROR: no coverable statements found in {arguments[0]}", file=sys.stderr)
        return 1
    percent = covered / statements * 100
    print(
        f"coverage: {percent:.2f}% ({covered}/{statements} statements), "
        f"floor: {floor:.2f}%"
    )
    if percent < floor:
        print(f"ERROR: coverage is below the floor of {floor:g} percent", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
