# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Tests for .github/workflows/tools/check_composer_audit.py (EG-SEC-32)."""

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
import check_composer_audit as audit
import known_unfixed


def sample_audit(advisories: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Build a composer audit JSON document with the given advisories.

    Args:
        advisories (dict[str, list[dict[str, Any]]]): Advisories keyed by package name.

    Returns:
        dict[str, Any]: Composer audit JSON document.
    """
    return {"advisories": advisories, "abandoned": [], "filter": [], "cooldown": []}


def sample_lock(packages: list[dict[str, str]]) -> dict[str, Any]:
    """Build a composer.lock JSON document with the given packages.

    Args:
        packages (list[dict[str, str]]): Package entries with name and version keys.

    Returns:
        dict[str, Any]: Composer.lock JSON document.
    """
    return {"packages": packages, "packages-dev": []}


def make_entry(
    ecosystem: str = "composer",
    vuln_id: str = "PKSA-1",
    package: str = "vendor/package",
    version: str = "1.0.0",
    issue: str = "#9",
    reason: str = "no fix yet",
) -> known_unfixed.KnownUnfixedEntry:
    """Build a validated known-unfixed entry for tests.

    Args:
        ecosystem (str): Entry ecosystem.
        vuln_id (str): Vulnerability identifier.
        package (str): Package name.
        version (str): Locked version.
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
        "ecosystem": "composer",
        "id": "PKSA-1",
        "package": "vendor/package",
        "version": "1.0.0",
        "issue": "#9",
        "reason": "no fix yet",
    }
    entry.update(overrides)
    return entry


def vuln(
    vuln_id: str = "PKSA-1",
    package: str = "vendor/package",
    version: str = "1.0.0",
    status: str = known_unfixed.FIX_NONE,
    versions: list[str] | None = None,
) -> dict[str, Any]:
    """Build a vulnerability record for audit_errors tests.

    Args:
        vuln_id (str): Vulnerability identifier.
        package (str): Package name.
        version (str): Locked version.
        status (str): Fix-availability status.
        versions (list[str] | None): Fix versions when available.

    Returns:
        dict[str, Any]: Vulnerability record with fix_availability.
    """
    return {
        "package": package,
        "version": version,
        "id": vuln_id,
        "fix_availability": known_unfixed.FixAvailability(status, versions or []),
    }


class LockedVersionsTests(unittest.TestCase):
    """Locked versions are mapped from composer.lock sections."""

    def test_packages_and_dev_mapped(self) -> None:
        lock = {
            "packages": [{"name": "a/b", "version": "1.0.0"}],
            "packages-dev": [{"name": "c/d", "version": "2.0.0"}],
        }
        self.assertEqual({"a/b": "1.0.0", "c/d": "2.0.0"}, audit.locked_versions(lock))

    def test_missing_sections_yield_empty(self) -> None:
        self.assertEqual({}, audit.locked_versions({}))

    def test_malformed_entries_skipped(self) -> None:
        lock = {"packages": [{"name": "a/b"}, "not-a-dict", {"version": "1.0"}]}
        self.assertEqual({}, audit.locked_versions(lock))


class CollectVulnerabilitiesTests(unittest.TestCase):
    """Composer audit JSON is flattened with strict shape validation."""

    def test_flattening(self) -> None:
        data = sample_audit(
            {
                "vendor/package": [
                    {
                        "advisoryId": "PKSA-1",
                        "cve": "CVE-2026-0001",
                        "affectedVersions": ">=1.0,<1.2.3",
                    }
                ]
            }
        )
        lock = sample_lock([{"name": "vendor/package", "version": "1.0.0"}])
        records = audit.collect_vulnerabilities(data, lock)
        self.assertEqual(1, len(records))
        self.assertEqual("vendor/package", records[0]["package"])
        self.assertEqual("1.0.0", records[0]["version"])
        self.assertEqual("PKSA-1", records[0]["id"])
        availability = records[0]["fix_availability"]
        self.assertEqual(known_unfixed.FIX_AVAILABLE, availability.status)
        self.assertEqual(["1.2.3"], availability.fix_versions)

    def test_clean_audit_yields_no_records(self) -> None:
        lock = sample_lock([{"name": "vendor/package", "version": "1.0.0"}])
        self.assertEqual([], audit.collect_vulnerabilities(sample_audit({}), lock))

    def test_cve_fallback_when_no_advisory_id(self) -> None:
        data = sample_audit({"vendor/package": [{"cve": "CVE-2026-0001", "affectedVersions": ">=1.0"}]})
        lock = sample_lock([{"name": "vendor/package", "version": "1.0.0"}])
        records = audit.collect_vulnerabilities(data, lock)
        self.assertEqual("CVE-2026-0001", records[0]["id"])
        self.assertEqual(known_unfixed.FIX_NONE, records[0]["fix_availability"].status)

    def test_missing_constraint_is_unknown_not_crash(self) -> None:
        data = sample_audit({"vendor/package": [{"advisoryId": "PKSA-1"}]})
        lock = sample_lock([{"name": "vendor/package", "version": "1.0.0"}])
        records = audit.collect_vulnerabilities(data, lock)
        self.assertEqual(known_unfixed.FIX_UNKNOWN, records[0]["fix_availability"].status)

    def test_missing_advisories_key_raises(self) -> None:
        """Regression: missing `advisories` silently flattened to zero."""
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities({}, sample_lock([]))

    def test_empty_advisories_list_is_valid_clean(self) -> None:
        """Composer returns `"advisories": []` for a clean audit."""
        records = audit.collect_vulnerabilities({"advisories": []}, sample_lock([]))
        self.assertEqual([], records)

    def test_non_empty_advisories_list_raises(self) -> None:
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities({"advisories": ["unexpected"]}, sample_lock([]))

    def test_non_dict_non_list_advisories_raises(self) -> None:
        """Regression: non-object non-list `advisories` silently flattened."""
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities({"advisories": "bad"}, sample_lock([]))

    def test_non_list_advisory_items_raises(self) -> None:
        """Regression: non-list advisory items silently flattened."""
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities({"advisories": {"pkg": "not-a-list"}}, sample_lock([]))

    def test_non_dict_advisory_raises(self) -> None:
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities(
                {"advisories": {"vendor/package": ["not-an-object"]}},
                sample_lock([{"name": "vendor/package", "version": "1.0.0"}]),
            )

    def test_advisory_without_id_raises(self) -> None:
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities(
                {"advisories": {"vendor/package": [{"affectedVersions": ">=1.0"}]}},
                sample_lock([{"name": "vendor/package", "version": "1.0.0"}]),
            )

    def test_unresolvable_locked_version_raises(self) -> None:
        """Regression: unknown version `?` silently flattened."""
        with self.assertRaises(ValueError):
            audit.collect_vulnerabilities(
                sample_audit({"vendor/package": [{"advisoryId": "PKSA-1", "affectedVersions": ">=1.0"}]}),
                sample_lock([]),
            )


class AuditErrorsTests(unittest.TestCase):
    """Findings are evaluated against the known-unfixed entries."""

    def test_unhandled_vulnerability_fails(self) -> None:
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_AVAILABLE, versions=["1.2.3"])], [])
        self.assertTrue(any("unhandled vulnerability" in error for error in errors))

    def test_allowlisted_without_fix_passes(self) -> None:
        entries = [make_entry()]
        self.assertEqual([], audit.audit_errors([vuln(status=known_unfixed.FIX_NONE)], entries))

    def test_allowlisted_with_fix_available_fails(self) -> None:
        entries = [make_entry()]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_AVAILABLE, versions=["1.2.3"])], entries)
        self.assertTrue(any("fix available" in error and "#9" in error for error in errors))

    def test_allowlisted_with_unknown_fix_fails_closed(self) -> None:
        entries = [make_entry()]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_UNKNOWN)], entries)
        self.assertTrue(any("unknown" in error for error in errors))

    def test_ecosystem_mismatch_does_not_authorize(self) -> None:
        entries = [make_entry(ecosystem="pip")]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_NONE)], entries)
        self.assertTrue(any("unhandled vulnerability" in error for error in errors))

    def test_version_mismatch_does_not_authorize(self) -> None:
        entries = [make_entry(version="1.0.0")]
        errors = audit.audit_errors([vuln(version="2.0.0", status=known_unfixed.FIX_NONE)], entries)
        self.assertTrue(any("unhandled vulnerability" in error for error in errors))

    def test_stale_composer_entry_fails(self) -> None:
        entries = [make_entry(vuln_id="PKSA-STALE", package="gone/pkg", version="9.9.9")]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_NONE)], entries)
        self.assertTrue(any("stale" in error for error in errors))

    def test_pip_entry_not_stale_for_composer(self) -> None:
        entries = [make_entry(ecosystem="pip", vuln_id="GHSA-1", package="example", version="1.0.0")]
        errors = audit.audit_errors([vuln(status=known_unfixed.FIX_NONE)], entries)
        self.assertFalse(any("stale" in error for error in errors))


class MainTests(unittest.TestCase):
    """The CLI runs the scanner and evaluates the findings."""

    def run_main(
        self,
        stdout: str,
        returncode: int,
        root: Path,
        lock_content: str | None = None,
        allowlist: str | None = None,
        api_response: dict[str, Any] | None = None,
        env: dict[str, str] | None = None,
    ) -> tuple[int, str]:
        """Run audit.main() with faked subprocess.run and GitHub API.

        Args:
            stdout (str): stdout the fake audit scanner returns.
            returncode (int): Exit code the fake audit scanner returns.
            root (Path): Repository root patched into the module under test.
            lock_content (str | None): composer.lock content to write.
            allowlist (str | None): known-unfixed.json content to write.
            api_response (dict[str, Any] | None): Mocked GitHub issue response.
            env (dict[str, str] | None): Environment overrides.

        Returns:
            tuple[int, str]: Exit code and captured stdout of the run.
        """

        def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            if "--version" in command:
                return subprocess.CompletedProcess(command, 0, "Composer 2.0.0", "")
            return subprocess.CompletedProcess(command, returncode, stdout, "")

        def fake_urlopen(request: object, **kwargs: object) -> Any:
            import email.message
            import urllib.response

            body = json.dumps(api_response or {"state": "open", "labels": [{"name": "security"}]}).encode()
            response = urllib.response.addinfourl(io.BytesIO(body), email.message.Message(), "https://api.github.com")
            response.code = 200
            return response

        if lock_content is not None:
            (root / audit.COMPOSER_LOCK).write_text(lock_content, encoding="utf-8")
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

    def test_no_lock_file_skips_with_empty_state(self) -> None:
        with TemporaryDirectory() as directory:
            code, out = self.run_main("", 0, Path(directory))
            self.assertEqual(0, code)
            self.assertIn("SKIP", out)

    def test_no_lock_with_malformed_state_exits_2(self) -> None:
        """Regression: SKIP returned before state validation."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            code, _ = self.run_main("", 0, root, allowlist="not json")
            self.assertEqual(2, code)

    def test_no_lock_with_stale_state_exits_1(self) -> None:
        """Regression: SKIP ignored stale entries when lockfile disappeared."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            allowlist = json.dumps({"entries": [entry_dict()]})
            code, out = self.run_main("", 0, root, allowlist=allowlist)
            self.assertEqual(1, code)
            self.assertIn("stale", out)

    def test_no_lock_with_other_ecosystem_state_skips(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            allowlist = json.dumps({"entries": [entry_dict(ecosystem="pip")]})
            code, out = self.run_main("", 0, root, allowlist=allowlist)
            self.assertEqual(0, code)
            self.assertIn("SKIP", out)

    def test_clean_audit_passes(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([{"name": "vendor/package", "version": "1.0.0"}]))
            payload = json.dumps(sample_audit({}))
            code, out = self.run_main(payload, 0, root, lock)
            self.assertEqual(0, code)
            self.assertIn("clean", out)

    def test_vulnerability_fails(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([{"name": "vendor/package", "version": "1.0.0"}]))
            payload = json.dumps(
                sample_audit({"vendor/package": [{"advisoryId": "PKSA-1", "affectedVersions": ">=1.0,<1.2.3"}]})
            )
            code, out = self.run_main(payload, 1, root, lock)
            self.assertEqual(1, code)
            self.assertIn("unhandled vulnerability", out)

    def test_exit_2_with_valid_clean_json_fails_closed(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([]))
            payload = json.dumps({"advisories": {}})
            code, out = self.run_main(payload, 2, root, lock)
            self.assertEqual(2, code)
            self.assertIn("scanner failed", out)

    def test_exit_1_with_zero_findings_exits_2(self) -> None:
        """Regression: scanner exit 1 with zero parsed findings returned 0."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([{"name": "vendor/package", "version": "1.0.0"}]))
            payload = json.dumps(sample_audit({}))
            code, out = self.run_main(payload, 1, root, lock)
            self.assertEqual(2, code)
            self.assertIn("zero vulnerabilities", out)

    def test_exit_0_with_findings_evaluates_normally(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([{"name": "vendor/package", "version": "1.0.0"}]))
            payload = json.dumps(
                sample_audit({"vendor/package": [{"advisoryId": "PKSA-1", "affectedVersions": ">=1.0,<1.2.3"}]})
            )
            code, out = self.run_main(payload, 0, root, lock)
            self.assertEqual(1, code)
            self.assertIn("unhandled vulnerability", out)

    def test_scanner_failure_fails_closed(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([]))
            code, _ = self.run_main("not json", 2, root, lock)
            self.assertEqual(2, code)

    def test_malformed_scanner_output_fails_closed(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([]))
            code, _ = self.run_main("not json", 0, root, lock)
            self.assertEqual(2, code)

    def test_missing_advisories_key_fails_closed(self) -> None:
        """Regression: `{"no_advisories": true}` silently flattened."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([]))
            code, _ = self.run_main('{"no_advisories": true}', 0, root, lock)
            self.assertEqual(2, code)

    def test_non_dict_non_list_advisories_fails_closed(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([]))
            code, _ = self.run_main('{"advisories": "bad"}', 0, root, lock)
            self.assertEqual(2, code)

    def test_malformed_lock_fails_closed(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            payload = json.dumps(sample_audit({}))
            code, _ = self.run_main(payload, 0, root, "not json")
            self.assertEqual(2, code)

    def test_malformed_allowlist_fails_closed(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([]))
            payload = json.dumps(sample_audit({}))
            code, _ = self.run_main(payload, 0, root, lock, allowlist='{"entries": [{"id": "PKSA-1"}]}')
            self.assertEqual(2, code)

    def test_empty_allowlist_needs_no_network(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([]))
            (root / audit.COMPOSER_LOCK).write_text(lock, encoding="utf-8")
            (root / known_unfixed.ALLOWLIST_FILE).write_text('{"entries": []}', encoding="utf-8")
            payload = json.dumps(sample_audit({}))
            output = io.StringIO()

            def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
                if "--version" in command:
                    return subprocess.CompletedProcess(command, 0, "Composer 2.0.0", "")
                return subprocess.CompletedProcess(command, 0, payload, "")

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

    def test_missing_github_token_exits_2(self) -> None:
        """Regression: infra errors were appended to findings and returned 1."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([{"name": "vendor/package", "version": "1.0.0"}]))
            payload = json.dumps(
                sample_audit({"vendor/package": [{"advisoryId": "PKSA-1", "affectedVersions": ">=1.0"}]})
            )
            code, out = self.run_main(
                payload,
                1,
                root,
                lock,
                allowlist=json.dumps({"entries": [entry_dict()]}),
                env={},
            )
            self.assertEqual(2, code)
            self.assertIn("GITHUB_TOKEN", out)

    def test_closed_issue_exits_1(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([{"name": "vendor/package", "version": "1.0.0"}]))
            payload = json.dumps(
                sample_audit({"vendor/package": [{"advisoryId": "PKSA-1", "affectedVersions": ">=1.0"}]})
            )
            code, out = self.run_main(
                payload,
                1,
                root,
                lock,
                allowlist=json.dumps({"entries": [entry_dict()]}),
                api_response={"state": "closed", "labels": [{"name": "security"}]},
            )
            self.assertEqual(1, code)
            self.assertIn("not open", out)


class RepositoryTests(unittest.TestCase):
    """The real composer audit runs as its own CI gate, not in the unit suite."""

    def test_real_audit_runs_as_dedicated_ci_gate(self) -> None:
        """Document that the live audit is covered by the php-quality job."""
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "eg.yml").read_text(encoding="utf-8")
        self.assertIn("python3 .github/workflows/tools/check_composer_audit.py", workflow)


if __name__ == "__main__":
    unittest.main()
