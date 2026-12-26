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


class FixVersionsFromConstraintTests(unittest.TestCase):
    """Fix versions are extracted from affectedVersions constraints."""

    def test_upper_bound_extracted(self) -> None:
        self.assertEqual(["1.2.3"], audit.fix_versions_from_constraint(">=1.0,<1.2.3"))

    def test_bare_upper_bound_extracted(self) -> None:
        self.assertEqual(["2.0.0"], audit.fix_versions_from_constraint("<2.0.0"))

    def test_no_upper_bound_yields_empty(self) -> None:
        self.assertEqual([], audit.fix_versions_from_constraint(">=1.0"))

    def test_multiple_ranges_extracted(self) -> None:
        self.assertEqual(["1.2.3", "2.1.0"], audit.fix_versions_from_constraint(">=1.0,<1.2.3|>=2.0,<2.1.0"))

    def test_wildcard_constraint_yields_empty(self) -> None:
        self.assertEqual([], audit.fix_versions_from_constraint("1.0.*"))

    def test_less_or_equal_not_treated_as_fix(self) -> None:
        self.assertEqual([], audit.fix_versions_from_constraint("<=1.2.3"))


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
        self.assertEqual(["1.2.3"], records[0]["fix_versions"])

    def test_clean_audit_yields_no_records(self) -> None:
        self.assertEqual([], audit.collect_vulnerabilities(sample_audit({}), sample_lock([])))

    def test_empty_advisories_list_yields_no_records(self) -> None:
        data: dict[str, Any] = {"advisories": [], "abandoned": []}
        self.assertEqual([], audit.collect_vulnerabilities(data, sample_lock([])))

    def test_cve_fallback_when_no_advisory_id(self) -> None:
        data = sample_audit({"vendor/package": [{"cve": "CVE-2026-0001", "affectedVersions": ">=1.0"}]})
        records = audit.collect_vulnerabilities(data, sample_lock([]))
        self.assertEqual("CVE-2026-0001", records[0]["id"])
        self.assertEqual([], records[0]["fix_versions"])

    def test_unknown_version_when_not_in_lock(self) -> None:
        data = sample_audit({"vendor/package": [{"advisoryId": "PKSA-1", "affectedVersions": ">=1.0"}]})
        records = audit.collect_vulnerabilities(data, sample_lock([]))
        self.assertEqual("?", records[0]["version"])


class AuditErrorsTests(unittest.TestCase):
    """Findings are evaluated against the known-unfixed allowlist."""

    def test_unhandled_vulnerability_fails(self) -> None:
        vulns = [{"package": "vendor/package", "version": "1.0.0", "id": "PKSA-1", "fix_versions": ["1.2.3"]}]
        errors = audit.audit_errors(vulns, [])
        self.assertTrue(any("unhandled vulnerability" in error for error in errors))

    def test_allowlisted_without_fix_passes(self) -> None:
        vulns = [{"package": "vendor/package", "version": "1.0.0", "id": "PKSA-1", "fix_versions": []}]
        allowlist = [{"id": "PKSA-1", "package": "vendor/package", "issue": "#9", "reason": "no fix yet"}]
        self.assertEqual([], audit.audit_errors(vulns, allowlist))

    def test_allowlisted_with_fix_available_fails(self) -> None:
        """The gate re-evaluates fix availability: a shipped fix must be adopted."""
        vulns = [{"package": "vendor/package", "version": "1.0.0", "id": "PKSA-1", "fix_versions": ["1.2.3"]}]
        allowlist = [{"id": "PKSA-1", "package": "vendor/package", "issue": "#9", "reason": "no fix yet"}]
        errors = audit.audit_errors(vulns, allowlist)
        self.assertTrue(any("fix available" in error and "#9" in error for error in errors))

    def test_allowlist_entry_for_other_package_does_not_match(self) -> None:
        vulns = [{"package": "vendor/package", "version": "1.0.0", "id": "PKSA-1", "fix_versions": []}]
        allowlist = [{"id": "PKSA-1", "package": "other/package", "issue": "#9"}]
        errors = audit.audit_errors(vulns, allowlist)
        self.assertTrue(any("unhandled vulnerability" in error for error in errors))


class LoadAllowlistTests(unittest.TestCase):
    """The known-unfixed list is loaded from the repository root."""

    def test_missing_file_means_empty_list(self) -> None:
        with TemporaryDirectory() as directory:
            self.assertEqual([], audit.load_allowlist(Path(directory)))

    def test_entries_are_loaded(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / audit.ALLOWLIST_FILE
            path.write_text(json.dumps({"entries": [{"id": "PKSA-1", "package": "x", "issue": "#1"}]}), encoding="utf-8")
            entries = audit.load_allowlist(Path(directory))
            self.assertEqual(1, len(entries))
            self.assertEqual("PKSA-1", entries[0]["id"])

    def test_invalid_structure_fails(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / audit.ALLOWLIST_FILE
            path.write_text('{"no_entries": true}', encoding="utf-8")
            with self.assertRaises(ValueError):
                audit.load_allowlist(Path(directory))


class MainTests(unittest.TestCase):
    """The CLI runs the scanner and evaluates the findings."""

    def run_main(
        self,
        stdout: str,
        returncode: int,
        root: Path,
        lock_content: str | None = None,
    ) -> tuple[int, str]:
        """Run audit.main() with a faked subprocess.run.

        Args:
            stdout (str): stdout the fake audit scanner returns.
            returncode (int): Exit code the fake audit scanner returns.
            root (Path): Repository root patched into the module under test.
            lock_content (str | None): composer.lock content to write, or None
                to omit the lock file.

        Returns:
            tuple[int, str]: Exit code and captured stdout of the run.
        """

        def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            if "--version" in command:
                return subprocess.CompletedProcess(command, 0, "Composer 2.0.0", "")
            return subprocess.CompletedProcess(command, returncode, stdout, "")

        if lock_content is not None:
            (root / audit.COMPOSER_LOCK).write_text(lock_content, encoding="utf-8")
        output = io.StringIO()
        with (
            patch("subprocess.run", side_effect=fake_run),
            patch.object(audit, "REPO_ROOT", root),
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


class RepositoryTests(unittest.TestCase):
    """The real composer audit runs as its own CI gate, not in the unit suite.

    The dedicated composer-audit CI step runs
    .github/workflows/tools/check_composer_audit.py against the real
    composer.lock in the php-quality job, which provides PHP and Composer.
    The unit suite stays deterministic and network-independent: a live
    scanner run here would depend on the runner having Composer available
    and on Packagist API availability.
    """

    def test_real_audit_runs_as_dedicated_ci_gate(self) -> None:
        """Document that the live audit is covered by the php-quality job."""
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "eg.yml").read_text(encoding="utf-8")
        self.assertIn("python3 .github/workflows/tools/check_composer_audit.py", workflow)


if __name__ == "__main__":
    unittest.main()
