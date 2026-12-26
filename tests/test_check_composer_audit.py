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

DIGEST_FIX = known_unfixed.FixAvailability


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
        "fix_availability": DIGEST_FIX(status, versions or []),
    }


class FixAvailabilityFromConstraintTests(unittest.TestCase):
    """Fix availability tri-state from affectedVersions constraints."""

    def test_strict_upper_bound_is_available(self) -> None:
        result = known_unfixed.fix_availability_from_constraint(">=1.0,<1.2.3")
        self.assertEqual(known_unfixed.FIX_AVAILABLE, result.status)
        self.assertEqual(["1.2.3"], result.fix_versions)

    def test_bare_strict_upper_bound_is_available(self) -> None:
        result = known_unfixed.fix_availability_from_constraint("<2.0.0")
        self.assertEqual(known_unfixed.FIX_AVAILABLE, result.status)
        self.assertEqual(["2.0.0"], result.fix_versions)

    def test_multiple_ranges_extracted(self) -> None:
        result = known_unfixed.fix_availability_from_constraint(">=1.0,<1.2.3|>=2.0,<2.1.0")
        self.assertEqual(known_unfixed.FIX_AVAILABLE, result.status)
        self.assertEqual(["1.2.3", "2.1.0"], result.fix_versions)

    def test_lower_bound_only_is_none(self) -> None:
        result = known_unfixed.fix_availability_from_constraint(">=1.0")
        self.assertEqual(known_unfixed.FIX_NONE, result.status)
        self.assertEqual([], result.fix_versions)

    def test_inclusive_upper_bound_is_unknown(self) -> None:
        """Regression: `<=1.2.3` previously returned [] (treated as no fix)."""
        result = known_unfixed.fix_availability_from_constraint("<=1.2.3")
        self.assertEqual(known_unfixed.FIX_UNKNOWN, result.status)

    def test_wildcard_is_unknown(self) -> None:
        """Regression: `1.0.*` previously returned [] (treated as no fix)."""
        result = known_unfixed.fix_availability_from_constraint("1.0.*")
        self.assertEqual(known_unfixed.FIX_UNKNOWN, result.status)

    def test_exact_version_is_unknown(self) -> None:
        result = known_unfixed.fix_availability_from_constraint("1.2.3")
        self.assertEqual(known_unfixed.FIX_UNKNOWN, result.status)

    def test_caret_constraint_is_unknown(self) -> None:
        result = known_unfixed.fix_availability_from_constraint("^1.0")
        self.assertEqual(known_unfixed.FIX_UNKNOWN, result.status)

    def test_empty_constraint_is_unknown(self) -> None:
        result = known_unfixed.fix_availability_from_constraint("")
        self.assertEqual(known_unfixed.FIX_UNKNOWN, result.status)

    def test_unparseable_constraint_is_unknown(self) -> None:
        result = known_unfixed.fix_availability_from_constraint("not-a-constraint!!!")
        self.assertEqual(known_unfixed.FIX_UNKNOWN, result.status)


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
    """Composer audit JSON is flattened into vulnerability records."""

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
        self.assertEqual([], audit.collect_vulnerabilities(sample_audit({}), sample_lock([])))

    def test_empty_advisories_list_yields_no_records(self) -> None:
        data: dict[str, Any] = {"advisories": [], "abandoned": []}
        self.assertEqual([], audit.collect_vulnerabilities(data, sample_lock([])))

    def test_cve_fallback_when_no_advisory_id(self) -> None:
        data = sample_audit({"vendor/package": [{"cve": "CVE-2026-0001", "affectedVersions": ">=1.0"}]})
        records = audit.collect_vulnerabilities(data, sample_lock([]))
        self.assertEqual("CVE-2026-0001", records[0]["id"])
        self.assertEqual(known_unfixed.FIX_NONE, records[0]["fix_availability"].status)

    def test_missing_constraint_is_unknown(self) -> None:
        data = sample_audit({"vendor/package": [{"advisoryId": "PKSA-1"}]})
        records = audit.collect_vulnerabilities(data, sample_lock([]))
        self.assertEqual(known_unfixed.FIX_UNKNOWN, records[0]["fix_availability"].status)

    def test_unknown_version_when_not_in_lock(self) -> None:
        data = sample_audit({"vendor/package": [{"advisoryId": "PKSA-1", "affectedVersions": ">=1.0"}]})
        records = audit.collect_vulnerabilities(data, sample_lock([]))
        self.assertEqual("?", records[0]["version"])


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
        """Regression: unknown fix availability must not let an entry pass."""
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
    ) -> tuple[int, str]:
        """Run audit.main() with faked subprocess.run and GitHub API.

        Args:
            stdout (str): stdout the fake audit scanner returns.
            returncode (int): Exit code the fake audit scanner returns.
            root (Path): Repository root patched into the module under test.
            lock_content (str | None): composer.lock content to write.
            allowlist (str | None): known-unfixed.json content to write.
            api_response (dict[str, Any] | None): Mocked GitHub issue response.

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

    def test_no_lock_file_skips(self) -> None:
        with TemporaryDirectory() as directory:
            code, out = self.run_main("", 0, Path(directory))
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
        """Regression: exit 2 with valid clean JSON previously returned 0."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([]))
            payload = json.dumps({"advisories": []})
            code, out = self.run_main(payload, 2, root, lock)
            self.assertEqual(2, code)
            self.assertIn("scanner failed", out)

    def test_exit_3_with_valid_json_fails_closed(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lock = json.dumps(sample_lock([]))
            payload = json.dumps(sample_audit({}))
            code, _ = self.run_main(payload, 3, root, lock)
            self.assertEqual(2, code)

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
            code, _ = self.run_main('{"no_advisories": true}', 0, root, lock)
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


class RepositoryTests(unittest.TestCase):
    """The real composer audit runs as its own CI gate, not in the unit suite."""

    def test_real_audit_runs_as_dedicated_ci_gate(self) -> None:
        """Document that the live audit is covered by the php-quality job."""
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "eg.yml").read_text(encoding="utf-8")
        self.assertIn("python3 .github/workflows/tools/check_composer_audit.py", workflow)


if __name__ == "__main__":
    unittest.main()
