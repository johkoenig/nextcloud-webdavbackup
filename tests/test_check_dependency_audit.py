# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Tests for .github/workflows/tools/check_dependency_audit.py (EG-SEC-32).

Adapted from the EG template's test_check_dependency_audit.py (MIT). The
scanner-invocation and flattening test cases are retained; the known-unfixed
tests now exercise the shared known_unfixed module: strict schema validation,
ecosystem+id+package+version matching, stale-entry detection, fail-closed
fix-availability tri-state, and mocked GitHub issue verification.
"""

import io
import json
import subprocess
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import check_dependency_audit as audit
import known_unfixed


def sample_audit(vulns: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a pip-audit JSON document with one dependency carrying vulns.

    Args:
        vulns (list[dict[str, Any]]): Vulnerability entries of the example dependency.

    Returns:
        dict[str, Any]: pip-audit JSON document with a single dependency.
    """
    return {"dependencies": [{"name": "example", "version": "1.0.0", "vulns": vulns}], "fixes": []}


def make_entry(
    ecosystem: str = "pip",
    vuln_id: str = "GHSA-1",
    package: str = "example",
    version: str = "1.0.0",
    issue: str = "#9",
    reason: str = "no fix yet",
) -> known_unfixed.KnownUnfixedEntry:
    """Build a validated known-unfixed entry for tests.

    Args:
        ecosystem (str): Entry ecosystem.
        vuln_id (str): Vulnerability identifier.
        package (str): Package name.
        version (str): Audited version.
        issue (str): Issue reference.
        reason (str): Justification text.

    Returns:
        known_unfixed.KnownUnfixedEntry: The constructed entry.
    """
    return known_unfixed.KnownUnfixedEntry(
        ecosystem=ecosystem,
        id=vuln_id,
        package=package,
        version=version,
        issue=issue,
        reason=reason,
    )


def avail(status: str, versions: list[str] | None = None) -> known_unfixed.FixAvailability:
    """Build a FixAvailability tri-state for tests.

    Args:
        status (str): One of "available", "none", "unknown".
        versions (list[str] | None): Fix versions when available.

    Returns:
        known_unfixed.FixAvailability: The constructed tri-state.
    """
    return known_unfixed.FixAvailability(status, versions or [])


def vuln(
    vuln_id: str = "GHSA-1",
    package: str = "example",
    version: str = "1.0.0",
    status: str = known_unfixed.FIX_NONE,
    versions: list[str] | None = None,
) -> dict[str, Any]:
    """Build a vulnerability record for audit_errors tests.

    Args:
        vuln_id (str): Vulnerability identifier.
        package (str): Package name.
        version (str): Audited version.
        status (str): Fix-availability status.
        versions (list[str] | None): Fix versions when available.

    Returns:
        dict[str, Any]: Vulnerability record with fix_availability.
    """
    return {
        "package": package,
        "version": version,
        "id": vuln_id,
        "fix_availability": avail(status, versions),
    }


class CollectVulnerabilitiesTests(unittest.TestCase):
    """pip-audit JSON is flattened into vulnerability records."""

    def test_flattening_with_fix_versions(self) -> None:
        data = sample_audit([{"id": "GHSA-1", "fix_versions": ["1.0.1"]}])
        records = audit.collect_vulnerabilities(data)
        self.assertEqual(1, len(records))
        self.assertEqual("example", records[0]["package"])
        self.assertEqual("GHSA-1", records[0]["id"])
        availability = records[0]["fix_availability"]
        self.assertEqual(known_unfixed.FIX_AVAILABLE, availability.status)
        self.assertEqual(["1.0.1"], availability.fix_versions)

    def test_clean_audit_yields_no_records(self) -> None:
        self.assertEqual([], audit.collect_vulnerabilities(sample_audit([])))

    def test_empty_fix_versions_means_none(self) -> None:
        data = sample_audit([{"id": "GHSA-1", "fix_versions": []}])
        records = audit.collect_vulnerabilities(data)
        self.assertEqual(known_unfixed.FIX_NONE, records[0]["fix_availability"].status)

    def test_missing_fix_versions_is_unknown(self) -> None:
        """Regression: a missing fix_versions field must not mean no fix."""
        data = sample_audit([{"id": "GHSA-1"}])
        records = audit.collect_vulnerabilities(data)
        self.assertEqual(known_unfixed.FIX_UNKNOWN, records[0]["fix_availability"].status)

    def test_null_fix_versions_is_unknown(self) -> None:
        data = sample_audit([{"id": "GHSA-1", "fix_versions": None}])
        records = audit.collect_vulnerabilities(data)
        self.assertEqual(known_unfixed.FIX_UNKNOWN, records[0]["fix_availability"].status)

    def test_non_list_fix_versions_is_unknown(self) -> None:
        data = sample_audit([{"id": "GHSA-1", "fix_versions": "1.0.1"}])
        records = audit.collect_vulnerabilities(data)
        self.assertEqual(known_unfixed.FIX_UNKNOWN, records[0]["fix_availability"].status)


class AuditErrorsTests(unittest.TestCase):
    """Findings are evaluated against the known-unfixed entries."""

    def test_unhandled_vulnerability_fails(self) -> None:
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_AVAILABLE, versions=["1.0.1"])], [])
        self.assertTrue(any("unhandled vulnerability" in error for error in errors))

    def test_allowlisted_without_fix_passes(self) -> None:
        entries = [make_entry()]
        self.assertEqual([], audit.audit_errors([vuln(status=known_unfixed.FIX_NONE)], entries))

    def test_allowlisted_with_fix_available_fails(self) -> None:
        entries = [make_entry()]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_AVAILABLE, versions=["1.0.1"])], entries)
        self.assertTrue(any("fix available" in error and "#9" in error for error in errors))

    def test_allowlisted_with_unknown_fix_fails_closed(self) -> None:
        """Regression: unknown fix availability must not let an entry pass."""
        entries = [make_entry()]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_UNKNOWN)], entries)
        self.assertTrue(any("unknown" in error for error in errors))

    def test_entry_missing_issue_field_fails_validation(self) -> None:
        """Regression: entries without an issue field were silently accepted."""
        with TemporaryDirectory() as directory:
            path = Path(directory) / known_unfixed.ALLOWLIST_FILE
            path.write_text(
                json.dumps({"entries": [{"ecosystem": "pip", "id": "GHSA-1", "package": "example",
                                          "version": "1.0.0", "reason": "no fix"}]}),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                known_unfixed.load_entries(Path(directory))

    def test_ecosystem_mismatch_does_not_authorize(self) -> None:
        """A composer entry must not authorize a pip finding."""
        entries = [make_entry(ecosystem="composer")]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_NONE)], entries)
        self.assertTrue(any("unhandled vulnerability" in error for error in errors))

    def test_version_mismatch_does_not_authorize(self) -> None:
        """An entry for version 1.0.0 must not authorize version 2.0.0."""
        entries = [make_entry(version="1.0.0")]
        errors = audit.audit_errors([vuln(version="2.0.0", status=known_unfixed.FIX_NONE)], entries)
        self.assertTrue(any("unhandled vulnerability" in error for error in errors))

    def test_entry_for_other_package_does_not_match(self) -> None:
        entries = [make_entry(package="other")]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_NONE)], entries)
        self.assertTrue(any("unhandled vulnerability" in error for error in errors))

    def test_stale_pip_entry_fails(self) -> None:
        """An entry matching no current pip finding is reported as stale."""
        entries = [make_entry(vuln_id="GHSA-STALE", package="gone", version="9.9.9")]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_NONE)], entries)
        self.assertTrue(any("stale" in error for error in errors))

    def test_composer_entry_not_stale_for_pip(self) -> None:
        """Entries of the other ecosystem are ignored by stale detection."""
        entries = [make_entry(ecosystem="composer", vuln_id="PKSA-1", package="vendor/pkg", version="1.0.0")]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_NONE)], entries)
        self.assertFalse(any("stale" in error for error in errors))


class MainTests(unittest.TestCase):
    """The CLI runs the scanner and evaluates the findings."""

    def run_main(
        self,
        stdout: str,
        returncode: int,
        files: list[str],
        root: Path,
        allowlist: str | None = None,
        api_response: dict[str, Any] | None = None,
    ) -> tuple[int, str]:
        """Run audit.main() with faked subprocess.run and GitHub API.

        Args:
            stdout (str): stdout the fake audit scanner returns.
            returncode (int): Exit code the fake audit scanner returns.
            files (list[str]): Requirements files the fake git ls-files returns.
            root (Path): Repository root patched into the module under test.
            allowlist (str | None): known-unfixed.json content to write.
            api_response (dict[str, Any] | None): Mocked GitHub issue response.

        Returns:
            tuple[int, str]: Exit code and captured stdout of the run.
        """

        def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            if "ls-files" in command:
                return subprocess.CompletedProcess(command, 0, "\n".join(files), "")
            return subprocess.CompletedProcess(command, returncode, stdout, "")

        def fake_urlopen(request: object, **kwargs: object) -> Any:
            import email.message
            import urllib.response

            body = json.dumps(api_response or {"state": "open", "labels": [{"name": "security"}]}).encode()
            response = urllib.response.addinfourl(io.BytesIO(body), email.message.Message(), "https://api.github.com")
            response.code = 200
            return response

        if allowlist is not None:
            (root / known_unfixed.ALLOWLIST_FILE).write_text(allowlist, encoding="utf-8")
        output = io.StringIO()
        with (
            patch("subprocess.run", side_effect=fake_run),
            patch.object(audit, "REPO_ROOT", root),
            patch("urllib.request.urlopen", side_effect=fake_urlopen),
            patch.dict("os.environ", {"GITHUB_TOKEN": "test-token", "GITHUB_REPOSITORY": "owner/repo"}),
            redirect_stdout(output),
        ):
            code = audit.main()
        return code, output.getvalue()

    def test_no_requirements_files_skips(self) -> None:
        with TemporaryDirectory() as directory:
            code, out = self.run_main("", 0, [], Path(directory))
            self.assertEqual(0, code)
            self.assertIn("SKIP", out)

    def test_clean_audit_passes(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            code, out = self.run_main(json.dumps(sample_audit([])), 0, ["requirements-ci.txt"], root)
            self.assertEqual(0, code)
            self.assertIn("clean", out)

    def test_vulnerability_fails(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            payload = json.dumps(sample_audit([{"id": "GHSA-1", "fix_versions": ["1.0.1"]}]))
            code, out = self.run_main(payload, 1, ["requirements-ci.txt"], root)
            self.assertEqual(1, code)
            self.assertIn("unhandled vulnerability", out)

    def test_scanner_failure_fails_closed(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            code, _ = self.run_main("", 2, ["requirements-ci.txt"], root)
            self.assertEqual(2, code)

    def test_malformed_scanner_output_fails_closed(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            code, _ = self.run_main("not json", 0, ["requirements-ci.txt"], root)
            self.assertEqual(2, code)

    def test_malformed_allowlist_fails_closed(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            code, _ = self.run_main(
                json.dumps(sample_audit([])),
                0,
                ["requirements-ci.txt"],
                root,
                allowlist='{"entries": [{"id": "GHSA-1"}]}',
            )
            self.assertEqual(2, code)

    def test_non_dict_allowlist_entry_fails_closed(self) -> None:
        """Regression: non-dict entries were silently discarded."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            code, _ = self.run_main(
                json.dumps(sample_audit([])),
                0,
                ["requirements-ci.txt"],
                root,
                allowlist='{"entries": ["not-an-object"]}',
            )
            self.assertEqual(2, code)

    def test_empty_allowlist_needs_no_network(self) -> None:
        """Empty state must not require GitHub API access."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            (root / known_unfixed.ALLOWLIST_FILE).write_text('{"entries": []}', encoding="utf-8")
            output = io.StringIO()

            def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                if "ls-files" in command:
                    return subprocess.CompletedProcess(command, 0, "requirements-ci.txt", "")
                return subprocess.CompletedProcess(command, 0, json.dumps(sample_audit([])), "")

            def fail_urlopen(request: object, **kwargs: object) -> Any:
                raise AssertionError("network access not expected for empty state")

            with (
                patch("subprocess.run", side_effect=fake_run),
                patch.object(audit, "REPO_ROOT", root),
                patch("urllib.request.urlopen", side_effect=fail_urlopen),
                patch.dict("os.environ", {}, clear=True),
                redirect_stdout(output),
            ):
                code = audit.main()
            self.assertEqual(0, code)

    def test_issue_without_security_label_fails(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            entry = {
                "ecosystem": "pip",
                "id": "GHSA-1",
                "package": "example",
                "version": "1.0.0",
                "issue": "#9",
                "reason": "no fix yet",
            }
            payload = json.dumps(sample_audit([{"id": "GHSA-1", "fix_versions": []}]))
            code, out = self.run_main(
                payload,
                1,
                ["requirements-ci.txt"],
                root,
                allowlist=json.dumps({"entries": [entry]}),
                api_response={"state": "open", "labels": [{"name": "bug"}]},
            )
            self.assertEqual(1, code)
            self.assertIn("security", out)

    def test_closed_issue_fails(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            entry = {
                "ecosystem": "pip",
                "id": "GHSA-1",
                "package": "example",
                "version": "1.0.0",
                "issue": "#9",
                "reason": "no fix yet",
            }
            payload = json.dumps(sample_audit([{"id": "GHSA-1", "fix_versions": []}]))
            code, out = self.run_main(
                payload,
                1,
                ["requirements-ci.txt"],
                root,
                allowlist=json.dumps({"entries": [entry]}),
                api_response={"state": "closed", "labels": [{"name": "security"}]},
            )
            self.assertEqual(1, code)
            self.assertIn("not open", out)

    def test_missing_github_token_fails_closed_when_entries_exist(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            entry = {
                "ecosystem": "pip",
                "id": "GHSA-1",
                "package": "example",
                "version": "1.0.0",
                "issue": "#9",
                "reason": "no fix yet",
            }
            (root / known_unfixed.ALLOWLIST_FILE).write_text(json.dumps({"entries": [entry]}), encoding="utf-8")
            payload = json.dumps(sample_audit([{"id": "GHSA-1", "fix_versions": []}]))

            def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                if "ls-files" in command:
                    return subprocess.CompletedProcess(command, 0, "requirements-ci.txt", "")
                return subprocess.CompletedProcess(command, 1, payload, "")

            output = io.StringIO()
            with (
                patch("subprocess.run", side_effect=fake_run),
                patch.object(audit, "REPO_ROOT", root),
                patch.dict("os.environ", {}, clear=True),
                redirect_stdout(output),
            ):
                code = audit.main()
            self.assertEqual(1, code)
            self.assertIn("GITHUB_TOKEN", output.getvalue())


class RepositoryTests(unittest.TestCase):
    """The real audit runs as its own CI gate, not in the unit suite."""

    def test_real_audit_runs_as_dedicated_ci_gate(self) -> None:
        """Document that the live audit is covered by the python-contracts job."""
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "eg.yml").read_text(encoding="utf-8")
        self.assertIn("python3 .github/workflows/tools/check_dependency_audit.py", workflow)
        self.assertIn("pip install -r requirements-ci.txt", workflow)


if __name__ == "__main__":
    unittest.main()
