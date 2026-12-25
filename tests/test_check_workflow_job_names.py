# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Tests for the workflow job name check (EG-DEV-50)."""

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import mock_open, patch

import support  # noqa: F401
import check_workflow_job_names


class JobNameTests(unittest.TestCase):
    """Exercise the job name check with synthetic workflow documents."""

    def test_job_with_name_passes(self) -> None:
        """A job with an explicit name attribute is accepted."""
        content = (
            "name: CI\n"
            "on: push\n"
            "jobs:\n"
            "  build:\n"
            "    name: build and test\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - name: a step\n"
            "        run: echo hi\n"
        )
        self.assertEqual([], check_workflow_job_names.jobs_without_name(content))

    def test_job_without_name_fails(self) -> None:
        """A job without a name attribute is reported by its ID."""
        content = (
            "name: CI\n"
            "jobs:\n"
            "  build:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - name: a step\n"
            "        run: echo hi\n"
        )
        self.assertEqual(["build"], check_workflow_job_names.jobs_without_name(content))

    def test_step_name_does_not_count_as_job_name(self) -> None:
        """A step-level name must not satisfy the job-level requirement."""
        content = (
            "jobs:\n"
            "  build:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - name: only a step name\n"
            "        run: echo hi\n"
        )
        self.assertEqual(["build"], check_workflow_job_names.jobs_without_name(content))

    def test_multiple_jobs_reported_independently(self) -> None:
        """Each job is evaluated on its own; named jobs stay silent."""
        content = (
            "jobs:\n"
            "  alpha:\n"
            "    name: alpha job\n"
            "    runs-on: ubuntu-latest\n"
            "  beta:\n"
            "    runs-on: ubuntu-latest\n"
            "  gamma:\n"
            "    name: gamma job\n"
            "    runs-on: ubuntu-latest\n"
        )
        self.assertEqual(["beta"], check_workflow_job_names.jobs_without_name(content))

    def test_top_level_key_after_jobs_ends_section(self) -> None:
        """Keys after the jobs section are not mistaken for jobs."""
        content = (
            "jobs:\n"
            "  build:\n"
            "    name: build\n"
            "    runs-on: ubuntu-latest\n"
            "permissions:\n"
            "  contents: read\n"
        )
        self.assertEqual([], check_workflow_job_names.jobs_without_name(content))

    def test_rule_codes_in_job_and_step_names_are_detected(self) -> None:
        """Both fully qualified and short rule codes are found in display names."""
        content = (
            "jobs:\n"
            "  triage:\n"
            "    name: EG-DEV-31: untriaged issues are labeled\n"
            "    steps:\n"
            "      - name: Semgrep gate (SEC-20)\n"
            "        run: echo scan\n"
        )
        self.assertEqual(
            ["EG-DEV-31", "SEC-20"],
            check_workflow_job_names.rule_codes_in_names(content),
        )

    def test_main_rejects_rule_coded_names_outside_eg(self) -> None:
        """A rule-coded check name in a utility workflow is rejected."""
        output = io.StringIO()
        content = "jobs:\n  triage:\n    name: EG-DEV-31: triage\n    runs-on: linux\n"
        with (
            patch.object(check_workflow_job_names.os.path, "isdir", return_value=True),
            patch.object(check_workflow_job_names.os, "listdir", return_value=["issue.yaml"]),
            patch("builtins.open", mock_open(read_data=content)),
            redirect_stdout(output),
        ):
            status = check_workflow_job_names.main()
        self.assertEqual(1, status)
        self.assertIn("outside eg.yml", output.getvalue())

    def test_main_allows_rule_coded_names_in_eg(self) -> None:
        """The EG pipeline may anchor its job and step names with rule codes."""
        output = io.StringIO()
        content = (
            "jobs:\n"
            "  quality:\n"
            "    name: DEV-50: quality gates pass\n"
            "    steps:\n"
            "      - name: Semgrep gate (SEC-20)\n"
            "        run: echo scan\n"
        )
        with (
            patch.object(check_workflow_job_names.os.path, "isdir", return_value=True),
            patch.object(check_workflow_job_names.os, "listdir", return_value=["eg.yml"]),
            patch("builtins.open", mock_open(read_data=content)),
            redirect_stdout(output),
        ):
            status = check_workflow_job_names.main()
        self.assertEqual(0, status, output.getvalue())

    def test_repository_workflows_pass(self) -> None:
        """The repository's own workflows satisfy the convention."""
        output = io.StringIO()
        with redirect_stdout(output):
            status = check_workflow_job_names.main()
        self.assertEqual(0, status, output.getvalue())

    def test_main_reports_errors(self) -> None:
        """The entry point fails when a workflow job lacks a name."""
        output = io.StringIO()
        with (
            patch.object(check_workflow_job_names.os.path, "isdir", return_value=True),
            patch.object(
                check_workflow_job_names.os,
                "listdir",
                return_value=["ci.yml"],
            ),
            patch("builtins.open", mock_open(read_data="jobs:\n  x:\n    runs-on: linux\n")),
            redirect_stdout(output),
        ):
            status = check_workflow_job_names.main()
        self.assertEqual(1, status)
        self.assertIn("EG-DEV-50", output.getvalue())


if __name__ == "__main__":
    unittest.main()
