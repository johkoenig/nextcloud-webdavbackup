# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors
"""Tests for .github/workflows/tools/check_version_history.py (version history integrity, EG-DEV-12)."""

import io
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import check_version_history as chk
import project_version


class RolloverErrorTests(unittest.TestCase):
    """rollover_errors enforces version history integrity (EG-DEV-12) and the post-release rollover."""

    def test_unchanged_stable_head_fails(self) -> None:
        errors = chk.rollover_errors("2.1.0", "2.1.0")
        self.assertTrue(
            any("stable" in error and "next dev version" in error for error in errors)
        )

    def test_newer_stable_head_fails(self) -> None:
        errors = chk.rollover_errors("2.1.0", "2.1.1")
        self.assertTrue(errors)

    def test_older_stable_head_fails(self) -> None:
        errors = chk.rollover_errors("2.1.0", "2.0.9")
        self.assertTrue(any("never decrease" in error for error in errors))

    def test_older_dev_head_fails(self) -> None:
        errors = chk.rollover_errors("2.1.0", "2.1.0-dev.0")
        self.assertTrue(any("never decrease" in error for error in errors))

    def test_newer_dev_head_passes(self) -> None:
        self.assertEqual(chk.rollover_errors("2.1.0", "2.2.0-dev.0"), [])

    def test_newer_minor_dev_head_passes(self) -> None:
        self.assertEqual(chk.rollover_errors("2.1.0", "2.2.0-dev.0"), [])

    def test_unchanged_dev_base_passes(self) -> None:
        self.assertEqual(chk.rollover_errors("2.1.0-dev.0", "2.1.0-dev.0"), [])

    def test_newer_dev_base_passes(self) -> None:
        self.assertEqual(chk.rollover_errors("2.1.0-dev.0", "2.1.0-dev.1"), [])

    def test_dev_to_stable_release_head_passes(self) -> None:
        self.assertEqual(chk.rollover_errors("2.1.0-dev.0", "2.1.0"), [])

    def test_dev_base_lower_stable_head_fails(self) -> None:
        """EG-DEV-12: a dev base must not be reduced to a lower stable version."""
        errors = chk.rollover_errors("2.2.0-dev.0", "2.1.0")
        self.assertTrue(
            any(
                "never decrease" in error and "lower than base" in error
                for error in errors
            )
        )

    def test_dev_base_older_dev_head_fails(self) -> None:
        """EG-DEV-12: a dev base must not roll back to an older dev version."""
        errors = chk.rollover_errors("2.2.0-dev.1", "2.2.0-dev.0")
        self.assertTrue(any("never decrease" in error for error in errors))

    def test_dev_base_lower_core_head_fails(self) -> None:
        errors = chk.rollover_errors("2.2.0-dev.0", "2.1.9-dev.0")
        self.assertTrue(any("never decrease" in error for error in errors))

    def test_invalid_base_version_fails(self) -> None:
        errors = chk.rollover_errors("not-a-version", "2.2.0-dev.0")
        self.assertTrue(any("invalid version" in error for error in errors))

    def test_invalid_head_version_fails(self) -> None:
        errors = chk.rollover_errors("2.1.0", "2026-12-27")
        self.assertTrue(any("invalid version" in error for error in errors))

    def test_pep440_unchanged_dev_base_passes(self) -> None:
        """PEP 440 development versions keep the unchanged dev-to-dev path."""
        self.assertEqual(chk.rollover_errors("2.1.0.dev0", "2.1.0.dev0"), [])

    def test_pep440_newer_dev_head_passes(self) -> None:
        self.assertEqual(chk.rollover_errors("2.1.0.dev0", "2.1.0.dev1"), [])

    def test_pep440_older_dev_head_fails(self) -> None:
        """EG-DEV-12: a PEP 440 dev base must not roll back to an older dev version."""
        errors = chk.rollover_errors("2.1.0.dev1", "2.1.0.dev0")
        self.assertTrue(any("never decrease" in error for error in errors))

    def test_stable_base_pep440_newer_dev_head_passes(self) -> None:
        """A stable base rolls into the next PEP 440 development release."""
        self.assertEqual(chk.rollover_errors("2.1.0", "2.1.1.dev0"), [])

    def test_pep440_dev_base_to_stable_head_passes(self) -> None:
        self.assertEqual(chk.rollover_errors("2.1.0.dev0", "2.1.0"), [])

    def test_pep440_stable_base_unchanged_pep440_dev_head_fails(self) -> None:
        """Same core: a suffixed PEP 440 head does not outrank the stable base."""
        errors = chk.rollover_errors("2.1.0", "2.1.0.dev0")
        self.assertTrue(any("never decrease" in error for error in errors))

    def test_cross_family_same_core_suffix_ambiguity_fails_closed(self) -> None:
        """SemVer -dev.0 versus PEP 440 .dev0 on one core is undecidable and fails closed."""
        errors = chk.rollover_errors("2.2.0-dev.0", "2.2.0.dev0")
        self.assertTrue(any("ambiguous" in error for error in errors))

    def test_cross_family_core_decision_passes(self) -> None:
        """Different cores decide across syntax families: mixed formats are supported."""
        self.assertEqual(chk.rollover_errors("2.2.0-dev.0", "2.2.1.dev0"), [])

    def test_cross_family_stable_base_newer_semver_head_passes(self) -> None:
        self.assertEqual(chk.rollover_errors("2.1.0", "2.1.1-dev.0"), [])

    def test_invalid_pep440_head_fails(self) -> None:
        errors = chk.rollover_errors("2.1.0", "2.1.0.devx")
        self.assertTrue(any("invalid version" in error for error in errors))


class MainTests(unittest.TestCase):
    """main wires version reads and the history integrity check together."""

    def run_main(
        self,
        argv: list[str],
        base_version: str = "2.0.0-dev.0",
        head_version: str = "2.0.0-dev.0",
    ) -> tuple[int, str]:
        """Run main() with mocked version reads and return (exit code, output).

        Args:
            argv (list[str]): Command-line arguments after the script name.
            base_version (str): Version returned by the mocked read at base.
            head_version (str): Version returned by the mocked read at head.

        Returns:
            tuple[int, str]: (exit code, printed output) of main().
        """
        buffer = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["check_version_history.py", *argv]),
            mock.patch.object(
                project_version,
                "resolve_project_version",
                side_effect=lambda root, rev=None, config_rev=None: (
                    base_version if rev == "base" else head_version
                ),
            ),
            redirect_stdout(buffer),
        ):
            code = chk.main()
        return code, buffer.getvalue()

    def test_base_read_uses_the_head_mapping(self) -> None:
        """The base source is read with the head revision's mapping."""
        with (
            mock.patch.object(
                sys, "argv", ["check_version_history.py", "base", "head"]
            ),
            mock.patch.object(
                project_version,
                "resolve_project_version",
                return_value="2.0.0-dev.0",
            ) as resolve,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(chk.main(), 0)
        self.assertEqual(
            [
                mock.call(chk.REPO_ROOT, rev="head"),
                mock.call(chk.REPO_ROOT, rev="base", config_rev="head"),
            ],
            resolve.call_args_list,
        )

    def test_usage_error(self) -> None:
        buffer = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["check_version_history.py"]),
            redirect_stdout(buffer),
        ):
            self.assertEqual(chk.main(), 2)

    def test_git_failure_returns_2(self) -> None:
        with (
            mock.patch.object(sys, "argv", ["x", "base", "head"]),
            mock.patch.object(
                project_version,
                "resolve_project_version",
                side_effect=RuntimeError("boom"),
            ),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(chk.main(), 2)

    def test_unchanged_dev_versions_pass(self) -> None:
        code, out = self.run_main(["base", "head"])
        self.assertEqual(code, 0)
        self.assertIn("passed", out)

    def test_stable_base_unchanged_stable_head_fails(self) -> None:
        code, out = self.run_main(
            ["base", "head"], base_version="2.1.0", head_version="2.1.0"
        )
        self.assertEqual(code, 1)
        self.assertIn("next dev version", out)

    def test_stable_base_newer_dev_head_passes(self) -> None:
        code, out = self.run_main(
            ["base", "head"], base_version="2.1.0", head_version="2.2.0-dev.0"
        )
        self.assertEqual(code, 0)
        self.assertIn("passed", out)

    def test_dev_base_lower_head_fails(self) -> None:
        """EG-DEV-12: main fails when the head version is lower than a dev base version."""
        code, out = self.run_main(
            ["base", "head"], base_version="2.2.0-dev.0", head_version="2.1.0"
        )
        self.assertEqual(code, 1)
        self.assertIn("never decrease", out)

    def test_dev_base_older_dev_head_fails(self) -> None:
        code, out = self.run_main(
            ["base", "head"], base_version="2.2.0-dev.1", head_version="2.2.0-dev.0"
        )
        self.assertEqual(code, 1)
        self.assertIn("never decrease", out)

    def test_dev_to_stable_release_head_passes(self) -> None:
        code, _ = self.run_main(
            ["base", "head"], base_version="2.1.0-dev.0", head_version="2.1.0"
        )
        self.assertEqual(code, 0)

    def test_pep440_dev_head_after_stable_base_passes(self) -> None:
        code, out = self.run_main(
            ["base", "head"], base_version="2.1.0", head_version="2.1.1.dev0"
        )
        self.assertEqual(code, 0)
        self.assertIn("passed", out)

    def test_cross_family_ambiguity_fails(self) -> None:
        code, out = self.run_main(
            ["base", "head"], base_version="2.2.0-dev.0", head_version="2.2.0.dev0"
        )
        self.assertEqual(code, 1)
        self.assertIn("ambiguous", out)


if __name__ == "__main__":
    unittest.main()
