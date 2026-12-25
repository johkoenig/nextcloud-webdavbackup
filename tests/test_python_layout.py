# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Python layout contract tests (EG-COD-11).

The pipeline tools live in .github/workflows/tools and their tests in the
top-level tests directory, because the ".github" path component is not a
valid Python package name. These two generic contracts keep that layout
intact:

- every tool module in .github/workflows/tools has a matching
  tests/test_<module>.py test module
- no test module exists below .github
"""

import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPOSITORY_ROOT / ".github" / "workflows" / "tools"
TESTS_DIR = REPOSITORY_ROOT / "tests"


def tool_modules() -> list[str]:
    """Return the module names of all pipeline tools.

    Returns:
        list[str]: Sorted module stems of every .github/workflows/tools/*.py
            file, excluding test modules and __init__.
    """
    return sorted(
        path.stem
        for path in TOOLS_DIR.glob("*.py")
        if not path.stem.startswith("test_") and path.stem != "__init__"
    )


class PythonLayoutTests(unittest.TestCase):
    """Keep the tools and tests directory layout aligned (EG-COD-11)."""

    def test_every_tool_module_has_tests(self) -> None:
        """Every tool module has a matching tests/test_<module>.py (EG-COD-11)."""
        self.assertTrue(TOOLS_DIR.is_dir(), "missing standard tools directory (EG-COD-11)")
        self.assertTrue(TESTS_DIR.is_dir(), "missing standard tests directory (EG-COD-11)")
        modules = tool_modules()
        self.assertTrue(modules, "no tool modules found in .github/workflows/tools (EG-COD-11)")
        tests = {path.stem for path in TESTS_DIR.glob("test_*.py")}
        for module in modules:
            with self.subTest(module=module):
                self.assertIn(
                    f"test_{module}",
                    tests,
                    f"tools/{module}.py has no matching tests/test_{module}.py (EG-COD-11)",
                )

    def test_github_workflows_are_test_free(self) -> None:
        """No test modules below .github; tests live in top-level tests/ (EG-COD-11)."""
        leftovers = sorted((REPOSITORY_ROOT / ".github").rglob("test_*.py"))
        self.assertEqual([], leftovers)


if __name__ == "__main__":
    unittest.main()
