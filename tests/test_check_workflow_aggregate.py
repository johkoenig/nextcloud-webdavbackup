# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Tests for the workflow aggregate contract check (EG-DEV-50, EG-DEV-50)."""

import io
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import mock_open, patch

import support  # noqa: F401
import check_workflow_aggregate


def make_workflow(jobs_yaml: str) -> str:
    """Wrap job definitions in a minimal workflow document.

    Args:
        jobs_yaml (str): YAML lines defining the content of the jobs section.

    Returns:
        str: A complete workflow document with name, on, and jobs keys.
    """
    return "name: Test\non: push\njobs:\n" + jobs_yaml


class ParseJobsTests(unittest.TestCase):
    """Exercise the line-based job parser."""

    def test_parses_single_job(self) -> None:
        content = make_workflow(
            "  build:\n    name: build\n    runs-on: ubuntu-latest\n"
        )
        jobs = check_workflow_aggregate.parse_jobs(content)
        self.assertEqual(1, len(jobs))
        self.assertEqual("build", jobs[0]["id"])
        self.assertEqual([], jobs[0]["needs"])
        self.assertFalse(jobs[0]["if_always"])

    def test_parses_aggregate_with_needs(self) -> None:
        content = make_workflow(
            "  aggregate:\n"
            "    name: all green\n"
            "    if: always()\n"
            "    needs:\n"
            "      - job_a\n"
            "      - job_b\n"
            "    runs-on: ubuntu-latest\n"
            "  job_a:\n"
            "    name: a\n"
            "    runs-on: ubuntu-latest\n"
            "  job_b:\n"
            "    name: b\n"
            "    runs-on: ubuntu-latest\n"
        )
        jobs = check_workflow_aggregate.parse_jobs(content)
        self.assertEqual(3, len(jobs))
        agg = next(j for j in jobs if j["id"] == "aggregate")
        self.assertTrue(agg["if_always"])
        self.assertEqual(["job_a", "job_b"], agg["needs"])

    def test_parses_inline_needs(self) -> None:
        """An inline needs list is parsed without losing job IDs."""
        content = make_workflow(
            "  aggregate:\n"
            "    if: always()\n"
            "    needs: [job_a, job_b]\n"
            "    runs-on: ubuntu-24.04\n"
            "  job_a:\n"
            "    runs-on: ubuntu-24.04\n"
            "  job_b:\n"
            "    runs-on: ubuntu-24.04\n"
        )
        jobs = check_workflow_aggregate.parse_jobs(content)
        aggregate = next(job for job in jobs if job["id"] == "aggregate")
        self.assertEqual(["job_a", "job_b"], aggregate["needs"])
        self.assertEqual([], check_workflow_aggregate.aggregate_errors(content))

    def test_needs_list_ends_at_next_job_level_key(self) -> None:
        content = make_workflow(
            "  aggregate:\n"
            "    if: always()\n"
            "    needs:\n"
            "      - job_a\n"
            "    runs-on: ubuntu-latest\n"
            "  job_a:\n"
            "    runs-on: ubuntu-latest\n"
        )
        jobs = check_workflow_aggregate.parse_jobs(content)
        agg = next(j for j in jobs if j["id"] == "aggregate")
        self.assertEqual(["job_a"], agg["needs"])

    def test_top_level_key_ends_jobs_section(self) -> None:
        content = make_workflow(
            "  build:\n    runs-on: ubuntu-latest\npermissions:\n  contents: read\n"
        )
        jobs = check_workflow_aggregate.parse_jobs(content)
        self.assertEqual(1, len(jobs))


class AggregateContractTests(unittest.TestCase):
    """Exercise the aggregate contract validation."""

    def test_single_job_workflow_passes(self) -> None:
        """A workflow with one job needs no aggregate."""
        content = make_workflow("  build:\n    runs-on: ubuntu-latest\n")
        self.assertEqual([], check_workflow_aggregate.aggregate_errors(content))

    def test_empty_workflow_passes(self) -> None:
        """A workflow with no jobs is trivially valid."""
        self.assertEqual([], check_workflow_aggregate.aggregate_errors("name: x\n"))

    def test_two_jobs_without_aggregate_fails(self) -> None:
        """Multiple jobs without an if:always() aggregate are rejected."""
        content = make_workflow(
            "  job_a:\n"
            "    runs-on: ubuntu-latest\n"
            "  job_b:\n"
            "    runs-on: ubuntu-latest\n"
        )
        errors = check_workflow_aggregate.aggregate_errors(content, "test.yml")
        self.assertTrue(any("if: always()" in e for e in errors))

    def test_valid_aggregate_passes(self) -> None:
        """An aggregate listing all other jobs passes."""
        content = make_workflow(
            "  aggregate:\n"
            "    if: always()\n"
            "    needs:\n"
            "      - job_a\n"
            "      - job_b\n"
            "    runs-on: ubuntu-latest\n"
            "  job_a:\n"
            "    runs-on: ubuntu-latest\n"
            "  job_b:\n"
            "    runs-on: ubuntu-latest\n"
        )
        self.assertEqual([], check_workflow_aggregate.aggregate_errors(content))

    def test_missing_job_in_needs_fails(self) -> None:
        """A job omitted from the aggregate needs list is rejected."""
        content = make_workflow(
            "  aggregate:\n"
            "    if: always()\n"
            "    needs:\n"
            "      - job_a\n"
            "    runs-on: ubuntu-latest\n"
            "  job_a:\n"
            "    runs-on: ubuntu-latest\n"
            "  job_b:\n"
            "    runs-on: ubuntu-latest\n"
        )
        errors = check_workflow_aggregate.aggregate_errors(content, "test.yml")
        self.assertTrue(any("job_b" in e for e in errors))

    def test_unknown_job_in_needs_fails(self) -> None:
        """A needs entry pointing to a non-existent job is rejected."""
        content = make_workflow(
            "  aggregate:\n"
            "    if: always()\n"
            "    needs:\n"
            "      - job_a\n"
            "      - nonexistent\n"
            "    runs-on: ubuntu-latest\n"
            "  job_a:\n"
            "    runs-on: ubuntu-latest\n"
        )
        errors = check_workflow_aggregate.aggregate_errors(content, "test.yml")
        self.assertTrue(any("nonexistent" in e for e in errors))

    def test_aggregate_needing_itself_fails(self) -> None:
        """An aggregate must not list itself in its needs."""
        content = make_workflow(
            "  aggregate:\n"
            "    if: always()\n"
            "    needs:\n"
            "      - aggregate\n"
            "      - job_a\n"
            "    runs-on: ubuntu-latest\n"
            "  job_a:\n"
            "    runs-on: ubuntu-latest\n"
        )
        errors = check_workflow_aggregate.aggregate_errors(content, "test.yml")
        self.assertTrue(any("itself" in e for e in errors))

    def test_multiple_aggregates_fails(self) -> None:
        """More than one if:always() job is rejected."""
        content = make_workflow(
            "  agg_one:\n"
            "    if: always()\n"
            "    needs:\n"
            "      - job_a\n"
            "    runs-on: ubuntu-latest\n"
            "  agg_two:\n"
            "    if: always()\n"
            "    needs:\n"
            "      - job_a\n"
            "    runs-on: ubuntu-latest\n"
            "  job_a:\n"
            "    runs-on: ubuntu-latest\n"
        )
        errors = check_workflow_aggregate.aggregate_errors(content, "test.yml")
        self.assertTrue(any("multiple aggregate" in e for e in errors))

    def test_synthetic_untracked_job_fails(self) -> None:
        """A synthetic workflow with an untracked suite job fails the check."""
        # Simulates the issue #105 scenario: e2e-playwright added but not
        # in the aggregate needs list.
        content = make_workflow(
            "  nextcloud:\n"
            "    if: always()\n"
            "    needs:\n"
            "      - phpunit\n"
            "      - encryption-test\n"
            "    runs-on: ubuntu-latest\n"
            "  phpunit:\n"
            "    runs-on: ubuntu-latest\n"
            "  encryption-test:\n"
            "    runs-on: ubuntu-latest\n"
            "  e2e-playwright:\n"
            "    runs-on: ubuntu-latest\n"
        )
        errors = check_workflow_aggregate.aggregate_errors(content, "nextcloud.yml")
        self.assertTrue(any("e2e-playwright" in e for e in errors))

    def test_synthetic_missing_needs_fails(self) -> None:
        """A synthetic workflow with no needs at all on the aggregate fails."""
        content = make_workflow(
            "  aggregate:\n"
            "    if: always()\n"
            "    runs-on: ubuntu-latest\n"
            "  job_a:\n"
            "    runs-on: ubuntu-latest\n"
        )
        errors = check_workflow_aggregate.aggregate_errors(content, "test.yml")
        self.assertTrue(any("job_a" in e for e in errors))


class RepositoryTests(unittest.TestCase):
    """The repository's own workflows satisfy the aggregate contract."""

    def test_repository_workflows_pass(self) -> None:
        """Root workflows satisfy the aggregate contract."""
        output = io.StringIO()
        with redirect_stdout(output):
            status = check_workflow_aggregate.main()
        self.assertEqual(0, status, output.getvalue())

    def test_main_reports_errors(self) -> None:
        """The entry point fails when a workflow violates the contract."""
        output = io.StringIO()
        bad_workflow = make_workflow(
            "  job_a:\n"
            "    runs-on: ubuntu-latest\n"
            "  job_b:\n"
            "    runs-on: ubuntu-latest\n"
        )
        with (
            patch.object(os.path, "isdir", return_value=True),
            patch.object(
                os,
                "listdir",
                return_value=["bad.yml"],
            ),
            patch("builtins.open", mock_open(read_data=bad_workflow)),
            redirect_stdout(output),
        ):
            status = check_workflow_aggregate.main()
        self.assertEqual(1, status)
        self.assertIn("if: always()", output.getvalue())


if __name__ == "__main__":
    unittest.main()
