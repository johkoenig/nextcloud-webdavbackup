# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Tests for the shared consumer project-version resolver."""

import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import project_version


class ProjectVersionTests(unittest.TestCase):
    """The declared Nextcloud XML source works in trees and revisions."""

    def write_source(self, root: Path) -> None:
        """Write a synthetic Nextcloud version source and mapping.

        Args:
            root (Path): Temporary repository root.
        """
        (root / "appinfo").mkdir()
        (root / "appinfo" / "info.xml").write_text(
            "<info><version>0.1.0-alpha.1</version></info>", encoding="utf-8"
        )
        (root / ".eg.yaml").write_text(
            "project_version_source:\n  file: appinfo/info.xml\n  selector: /info/version\n",
            encoding="utf-8",
        )

    def test_nextcloud_xml_source_passes(self) -> None:
        """The declared XML selector resolves the static project version."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_source(root)
            self.assertEqual(
                "0.1.0-alpha.1", project_version.resolve_project_version(root)
            )

    def test_git_revision_reads_both_declared_files(self) -> None:
        """Revision reads use the same mapping and XML selector as the tree."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_source(root)

            def fake_run(
                command: list[str], **kwargs: object
            ) -> subprocess.CompletedProcess[str]:
                """Return the requested synthetic file at the Git revision.

                Args:
                    command (list[str]): Git command under test.
                    **kwargs (object): Ignored subprocess keyword arguments.

                Returns:
                    subprocess.CompletedProcess[str]: Synthetic command result.
                """
                del kwargs
                relative = command[-1].split(":", 1)[1]
                content = (root / relative).read_text(encoding="utf-8")
                return subprocess.CompletedProcess(command, 0, content, "")

            with patch("subprocess.run", side_effect=fake_run) as run:
                self.assertEqual(
                    "0.1.0-alpha.1",
                    project_version.resolve_project_version(root, "abc123"),
                )
            self.assertEqual(2, run.call_count)

    def test_head_mapping_can_read_legacy_base_revision(self) -> None:
        """A head mapping resolves a base that predates the mapping."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_source(root)

            def fake_run(
                command: list[str], **kwargs: object
            ) -> subprocess.CompletedProcess[str]:
                """Return synthetic files and reject a legacy base-config read.

                Args:
                    command (list[str]): Git command under test.
                    **kwargs (object): Ignored subprocess keyword arguments.

                Returns:
                    subprocess.CompletedProcess[str]: Synthetic command result.

                Raises:
                    AssertionError: When the legacy base config is read.
                """
                del kwargs
                revision, relative = command[-1].split(":", 1)
                if revision == "base" and relative == ".eg.yaml":
                    raise AssertionError("legacy base config should not be read")
                content = (root / relative).read_text(encoding="utf-8")
                return subprocess.CompletedProcess(command, 0, content, "")

            with patch("subprocess.run", side_effect=fake_run) as run:
                self.assertEqual(
                    "0.1.0-alpha.1",
                    project_version.resolve_project_version(
                        root, "base", config_rev="head"
                    ),
                )
            requests = [call.args[0][-1] for call in run.call_args_list]
            self.assertEqual(
                ["head:.eg.yaml", "base:appinfo/info.xml"], requests
            )

    def test_missing_mapping_fails_closed(self) -> None:
        """The EG pin is never used as an implicit project-version fallback."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".eg.yaml").write_text(
                "guidelines_version: 3.0.0\n", encoding="utf-8"
            )
            with self.assertRaises(RuntimeError):
                project_version.resolve_project_version(root)


if __name__ == "__main__":
    unittest.main()
