# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Tests for the exception-safety gate (EG-COD-40). Synthetic data only."""

import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import check_exception_handling


def completed(returncode: int) -> subprocess.CompletedProcess[str]:
    """Build a finished process result for ruff mocks.

    Args:
        returncode (int): Exit code the mock scanner reports.

    Returns:
        subprocess.CompletedProcess[str]: The mocked process result.
    """
    return subprocess.CompletedProcess(["ruff"], returncode, stdout="ruff output", stderr="")


class ExceptionHandlingTests(unittest.TestCase):
    """Cover swallowed, reported, and justified exceptions."""

    def run_on(self, source: str) -> int:
        """Write source to a temporary file and run the gate on it.

        Args:
            source (str): Python source code to scan.

        Returns:
            int: The gate's exit code.
        """
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.py"
            path.write_text(source, encoding="utf-8")
            return check_exception_handling.run_ruff(str(path))

    def test_blind_catch_fails(self) -> None:
        """A blind except Exception is a violation."""
        self.assertEqual(1, self.run_on("try:\n    pass\nexcept Exception:\n    pass\n"))

    def test_try_except_pass_fails(self) -> None:
        """Swallowing a broad exception with pass is a violation."""
        self.assertEqual(1, self.run_on("try:\n    pass\nexcept Exception:\n    pass\n"))

    def test_try_except_continue_fails(self) -> None:
        """Swallowing a broad exception with continue is a violation."""
        self.assertEqual(1, self.run_on("for item in []:\n    try:\n        pass\n    except Exception:\n        continue\n"))

    def test_narrow_catch_with_pass_passes(self) -> None:
        """A narrow catch is inside the trust boundary; reporting is a review matter."""
        self.assertEqual(0, self.run_on("try:\n    pass\nexcept ValueError:\n    pass\n"))

    def test_reported_exception_passes(self) -> None:
        """Catching narrowly and reporting is allowed."""
        self.assertEqual(0, self.run_on("try:\n    pass\nexcept ValueError as error:\n    print(error)\n"))

    def test_justified_noqa_passes(self) -> None:
        """A documented trust boundary exception with noqa is allowed."""
        source = "try:\n    pass\nexcept Exception:  # noqa: BLE001 - trust boundary\n    print('warning')\n"
        self.assertEqual(0, self.run_on(source))

    def test_repository_exceptions_are_never_swallowed(self) -> None:
        """The real tools and tests pass the gate (dogfooding)."""
        self.assertEqual(0, check_exception_handling.main())


class MainTargetTests(unittest.TestCase):
    """The CLI scans the tools directory and the top-level tests directory."""

    def run_main(self, root: Path) -> list[list[str]]:
        """Run main() against a fake repository with a mocked ruff.

        Args:
            root (Path): Fake repository root with a .github/workflows/tools
                directory and, optionally, a tests directory.

        Returns:
            list[list[str]]: The ruff command lines main() executed.
        """
        commands: list[list[str]] = []

        def capturing_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            """Record the ruff command and report success.

            Args:
                command (list[str]): Ruff command line (recorded).
                **kwargs (object): Further subprocess.run arguments (unused).

            Returns:
                subprocess.CompletedProcess[str]: A successful process result.
            """
            commands.append(command)
            return completed(0)

        with (
            patch.object(check_exception_handling, "REPO_ROOT", root),
            patch.object(subprocess, "run", side_effect=capturing_run),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(0, check_exception_handling.main())
        return commands

    def test_tools_and_tests_are_scanned(self) -> None:
        """Both the tools and the tests/pipeline directory join the scan targets."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tools = root / ".github" / "workflows" / "tools"
            tools.mkdir(parents=True)
            (tools / "example.py").write_text("x = 1\n", encoding="utf-8")
            (root / "tests" / "pipeline").mkdir(parents=True)
            (root / "tests" / "pipeline" / "test_example.py").write_text("x = 1\n", encoding="utf-8")
            commands = self.run_main(root)
            self.assertEqual(2, len(commands))
            self.assertIn(".github/workflows/tools", commands[0])
            self.assertIn("tests/pipeline", commands[1])

    def test_missing_tests_directory_scans_tools_only(self) -> None:
        """Without a tests/pipeline directory only the tools are scanned."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tools = root / ".github" / "workflows" / "tools"
            tools.mkdir(parents=True)
            (tools / "example.py").write_text("x = 1\n", encoding="utf-8")
            commands = self.run_main(root)
            self.assertEqual(1, len(commands))
            self.assertIn(".github/workflows/tools", commands[0])

    def test_violation_in_any_target_fails(self) -> None:
        """A violation in one target fails the gate even when the other is clean."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tools = root / ".github" / "workflows" / "tools"
            tools.mkdir(parents=True)
            (tools / "example.py").write_text("x = 1\n", encoding="utf-8")
            (root / "tests" / "pipeline").mkdir(parents=True)
            (root / "tests" / "pipeline" / "test_example.py").write_text("x = 1\n", encoding="utf-8")
            responses = iter([completed(0), completed(1)])

            def failing_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                """Return clean for the tools scan and a violation for tests.

                Args:
                    command (list[str]): Ruff command line (unused).
                    **kwargs (object): Further subprocess.run arguments (unused).

                Returns:
                    subprocess.CompletedProcess[str]: The next mocked result.
                """
                return next(responses)

            with (
                patch.object(check_exception_handling, "REPO_ROOT", root),
                patch.object(subprocess, "run", side_effect=failing_run),
                redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(1, check_exception_handling.main())


if __name__ == "__main__":
    unittest.main()
