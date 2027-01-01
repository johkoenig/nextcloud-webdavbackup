# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors
"""Tests for .github/workflows/tools/check_test_assertions.py (EG-COD-52). Synthetic data only."""

import ast
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import check_test_assertions as assertions


def first_assert(source: str) -> ast.Assert:
    """Parse source and return its first Assert node.

    Args:
        source (str): Python source containing one assert statement.

    Returns:
        ast.Assert: The first assert node of the parsed module.

    Raises:
        ValueError: When the source contains no assert statement.
    """
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Assert):
            return node
    raise ValueError("source contains no assert statement")


class AssertionDefinitionTests(unittest.TestCase):
    """Bare asserts are classified by their comparisons."""

    def test_equality_comparison_is_defined(self) -> None:
        self.assertTrue(
            assertions.assertion_is_defined(first_assert("assert result == 35.70\n"))
        )

    def test_ordering_comparison_is_defined(self) -> None:
        self.assertTrue(
            assertions.assertion_is_defined(
                first_assert("assert abs(a - b) < epsilon\n")
            )
        )

    def test_membership_comparison_is_defined(self) -> None:
        self.assertTrue(
            assertions.assertion_is_defined(first_assert("assert item in items\n"))
        )

    def test_identity_with_none_is_defined(self) -> None:
        self.assertTrue(
            assertions.assertion_is_defined(first_assert("assert result is None\n"))
        )

    def test_truthy_only_assert_is_not_defined(self) -> None:
        self.assertFalse(
            assertions.assertion_is_defined(first_assert("assert result\n"))
        )

    def test_call_only_assert_is_not_defined(self) -> None:
        self.assertFalse(
            assertions.assertion_is_defined(first_assert("assert validate(result)\n"))
        )

    def test_is_not_none_is_not_defined(self) -> None:
        self.assertFalse(
            assertions.assertion_is_defined(first_assert("assert result is not None\n"))
        )

    def test_is_not_nan_is_not_defined(self) -> None:
        self.assertFalse(
            assertions.assertion_is_defined(first_assert("assert result is not NaN\n"))
        )

    def test_weak_and_strong_comparison_is_defined(self) -> None:
        source = "assert result is not None and count == 3\n"
        self.assertTrue(assertions.assertion_is_defined(first_assert(source)))


class FindWeakAssertionsTests(unittest.TestCase):
    """File-level findings name file and line of weak asserts."""

    def test_weak_assert_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test_sample.py"
            path.write_text(
                "def test_x():\n    assert result\n    assert count == 3\n",
                encoding="utf-8",
            )
            findings = assertions.find_weak_assertions(path)
        self.assertEqual(1, len(findings))
        self.assertIn("test_sample.py:2", findings[0])

    def test_unparseable_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test_broken.py"
            path.write_text("def broken(:\n", encoding="utf-8")
            findings = assertions.find_weak_assertions(path)
        self.assertEqual(1, len(findings))
        self.assertIn("unparseable", findings[0])


class MainTests(unittest.TestCase):
    """The CLI scans git-tracked test files."""

    def test_git_failure_returns_2(self) -> None:
        with patch("subprocess.run") as run:
            run.return_value.returncode = 1
            run.return_value.stderr = "boom"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(2, assertions.main())


class RepositoryTests(unittest.TestCase):
    """The real repository test suite states concrete expectations."""

    def test_repository_assertions_are_defined(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            code = assertions.main()
        self.assertEqual(code, 0, output.getvalue())


if __name__ == "__main__":
    unittest.main()
