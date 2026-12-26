# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Tests for .github/workflows/tools/check_dependency_audit.py (EG-SEC-32).

Adapted from the EG template's test_check_dependency_audit.py (MIT). Covers
strict JSON shape validation, scanner exit-1/zero-findings consistency,
known-unfixed state on SKIP paths, issue verification exit-code split, and
fail-closed fix-availability tri-state.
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


def sample_audit(vulns: list[Any]) -> dict[str, Any]:
    """Build a pip-audit JSON document with one dependency carrying vulns.

    Args:
        vulns (list[Any]): Vulnerability entries of the example dependency.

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


def entry_dict(**overrides: Any) -> dict[str, Any]:
    """Build a known-unfixed entry dict for JSON serialization.

    Args:
        **overrides (Any): Field overrides.

    Returns:
        dict[str, Any]: Entry dictionary.
    """
    entry: dict[str, Any] = {
        "ecosystem": "pip",
        "id": "GHSA-1",
        "package": "example",
        "version": "1.0.0",
        "issue": "#9",
        "reason": "no fix yet",
    }
    entry.update(overrides)
    return entry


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
    """pip-audit JSON is flattened with strict shape validation."""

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
        data = sample_audit([{"id": "GHSA-1"}])
        records = audit.collect_vulnerabilities(data)
        self.assertEqual(known_unfixed.FIX_UNKNOWN, records[0]["fix_availability"].status)

    def test_missing_dependencies_key_raises(self) -> None:
        """Regression: `{}` silently flattened to zero findings."""
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities({})

    def test_non_list_dependencies_raises(self) -> None:
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities({"dependencies": "bad"})

    def test_non_dict_dependency_raises(self) -> None:
        """Regression: `{"dependencies":["bad"]}` silently flattened."""
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities({"dependencies": ["bad"]})

    def test_dependency_without_name_raises(self) -> None:
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities({"dependencies": [{"version": "1.0.0", "vulns": []}]})

    def test_dependency_without_version_raises(self) -> None:
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities({"dependencies": [{"name": "example", "vulns": []}]})

    def test_dependency_without_vulns_raises(self) -> None:
        """Regression: a dependency without `vulns` silently flattened."""
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities({"dependencies": [{"name": "example", "version": "1.0.0"}]})

    def test_non_dict_vuln_raises(self) -> None:
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities(sample_audit(["not-an-object"]))

    def test_vuln_without_id_raises(self) -> None:
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities(sample_audit([{"fix_versions": []}]))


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
        entries = [make_entry()]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_UNKNOWN)], entries)
        self.assertTrue(any("unknown" in error for error in errors))

    def test_ecosystem_mismatch_does_not_authorize(self) -> None:
        entries = [make_entry(ecosystem="composer")]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_NONE)], entries)
        self.assertTrue(any("unhandled vulnerability" in error for error in errors))

    def test_version_mismatch_does_not_authorize(self) -> None:
        entries = [make_entry(version="1.0.0")]
        errors = audit.audit_errors([vuln(version="2.0.0", status=known_unfixed.FIX_NONE)], entries)
        self.assertTrue(any("unhandled vulnerability" in error for error in errors))

    def test_stale_pip_entry_fails(self) -> None:
        entries = [make_entry(vuln_id="GHSA-STALE", package="gone", version="9.9.9")]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_NONE)], entries)
        self.assertTrue(any("stale" in error for error in errors))

    def test_composer_entry_not_stale_for_pip(self) -> None:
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
        env: dict[str, str] | None = None,
    ) -> tuple[int, str]:
        """Run audit.main() with faked subprocess.run and GitHub API.

        Args:
            stdout (str): stdout the fake audit scanner returns.
            returncode (int): Exit code the fake audit scanner returns.
            files (list[str]): Requirements files the fake git ls-files returns.
            root (Path): Repository root patched into the module under test.
            allowlist (str | None): known-unfixed.json content to write.
            api_response (dict[str, Any] | None): Mocked GitHub issue response.
            env (dict[str, str] | None): Environment overrides.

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
        base_env = {"GITHUB_TOKEN": "test-token", "GITHUB_REPOSITORY": "owner/repo"}
        if env is not None:
            base_env = env
        output = io.StringIO()
        with (
            patch("subprocess.run", side_effect=fake_run),
            patch.object(audit, "REPO_ROOT", root),
            patch("urllib.request.urlopen", side_effect=fake_urlopen),
            patch.dict("os.environ", base_env, clear=True),
            redirect_stdout(output),
        ):
            code = audit.main()
        return code, output.getvalue()

    def test_no_requirements_files_skips_with_empty_state(self) -> None:
        with TemporaryDirectory() as directory:
            code, out = self.run_main("", 0, [], Path(directory))
            self.assertEqual(0, code)
            self.assertIn("SKIP", out)

    def test_no_requirements_with_malformed_state_exits_2(self) -> None:
        """Regression: SKIP returned before state validation."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            code, _ = self.run_main("", 0, [], root, allowlist="not json")
            self.assertEqual(2, code)

    def test_no_requirements_with_stale_state_exits_1(self) -> None:
        """Regression: SKIP ignored stale entries when manifest disappeared."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            allowlist = json.dumps({"entries": [entry_dict()]})
            code, out = self.run_main("", 0, [], root, allowlist=allowlist)
            self.assertEqual(1, code)
            self.assertIn("stale", out)

    def test_no_requirements_with_other_ecosystem_state_skips(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            allowlist = json.dumps({"entries": [entry_dict(ecosystem="composer")]})
            code, out = self.run_main("", 0, [], root, allowlist=allowlist)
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

    def test_exit_1_with_zero_findings_exits_2(self) -> None:
        """Regression: scanner exit 1 with zero parsed findings printed clean."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            payload = json.dumps(sample_audit([]))
            code, out = self.run_main(payload, 1, ["requirements-ci.txt"], root)
            self.assertEqual(2, code)
            self.assertIn("zero vulnerabilities", out)

    def test_exit_0_with_findings_evaluates_normally(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            payload = json.dumps(sample_audit([{"id": "GHSA-1", "fix_versions": ["1.0.1"]}]))
            code, out = self.run_main(payload, 0, ["requirements-ci.txt"], root)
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

    def test_malformed_json_shape_fails_closed(self) -> None:
        """Regression: `{}` silently flattened to zero findings and passed."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            code, _ = self.run_main("{}", 0, ["requirements-ci.txt"], root)
            self.assertEqual(2, code)

    def test_non_list_dependencies_fails_closed(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            code, _ = self.run_main('{"dependencies": ["bad"]}', 0, ["requirements-ci.txt"], root)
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

    def test_empty_allowlist_needs_no_network(self) -> None:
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

    def test_issue_without_security_label_exits_1(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            payload = json.dumps(sample_audit([{"id": "GHSA-1", "fix_versions": []}]))
            code, out = self.run_main(
                payload,
                1,
                ["requirements-ci.txt"],
                root,
                allowlist=json.dumps({"entries": [entry_dict()]}),
                api_response={"state": "open", "labels": [{"name": "bug"}]},
            )
            self.assertEqual(1, code)
            self.assertIn("security", out)

    def test_closed_issue_exits_1(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            payload = json.dumps(sample_audit([{"id": "GHSA-1", "fix_versions": []}]))
            code, out = self.run_main(
                payload,
                1,
                ["requirements-ci.txt"],
                root,
                allowlist=json.dumps({"entries": [entry_dict()]}),
                api_response={"state": "closed", "labels": [{"name": "security"}]},
            )
            self.assertEqual(1, code)
            self.assertIn("not open", out)

    def test_missing_github_token_exits_2(self) -> None:
        """Regression: infra errors were appended to findings and returned 1."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            payload = json.dumps(sample_audit([{"id": "GHSA-1", "fix_versions": []}]))
            code, out = self.run_main(
                payload,
                1,
                ["requirements-ci.txt"],
                root,
                allowlist=json.dumps({"entries": [entry_dict()]}),
                env={},
            )
            self.assertEqual(2, code)
            self.assertIn("GITHUB_TOKEN", out)

    def test_api_error_exits_2(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text("example==1.0.0\n", encoding="utf-8")
            payload = json.dumps(sample_audit([{"id": "GHSA-1", "fix_versions": []}]))

            def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                if "ls-files" in command:
                    return subprocess.CompletedProcess(command, 0, "requirements-ci.txt", "")
                return subprocess.CompletedProcess(command, 1, payload, "")

            def fail_urlopen(request: object, **kwargs: object) -> Any:
                raise OSError("network down")

            output = io.StringIO()
            with (
                patch("subprocess.run", side_effect=fake_run),
                patch.object(audit, "REPO_ROOT", root),
                patch("urllib.request.urlopen", side_effect=fail_urlopen),
                patch.dict("os.environ", {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r"}, clear=True),
                redirect_stdout(output),
            ):
                (root / known_unfixed.ALLOWLIST_FILE).write_text(
                    json.dumps({"entries": [entry_dict()]}), encoding="utf-8"
                )
                code = audit.main()
            self.assertEqual(2, code)


class RepositoryTests(unittest.TestCase):
    """The real audit runs as its own CI gate, not in the unit suite."""

    def test_real_audit_runs_as_dedicated_ci_gate(self) -> None:
        """Document that the live audit is covered by the python-contracts job."""
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "eg.yml").read_text(encoding="utf-8")
        self.assertIn("python3 .github/workflows/tools/check_dependency_audit.py", workflow)
        self.assertIn("pip install -r requirements-ci.txt", workflow)


if __name__ == "__main__":
    unittest.main()
