# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Tests for the multi-ecosystem dependency audit (EG-SEC-32)."""

import io
import json
import subprocess
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch

import support  # noqa: F401
import check_dependency_audit as audit


def sample_pip_audit(vulns: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a pip-audit document with one dependency.

    Args:
        vulns (list[dict[str, Any]]): Vulnerabilities assigned to the dependency.

    Returns:
        dict[str, Any]: Synthetic pip-audit document.
    """
    return {
        "dependencies": [{"name": "example", "version": "1.0.0", "vulns": vulns}],
        "fixes": [],
    }


def sample_composer_audit() -> dict[str, Any]:
    """Build a Composer audit document with one advisory.

    Returns:
        dict[str, Any]: Synthetic Composer audit document.
    """
    return {
        "advisories": {
            "example/package": [
                {
                    "remoteId": "GHSA-1",
                    "advisoryId": "PKSA-1",
                    "affectedVersions": "<1.0.1",
                }
            ]
        },
        "abandoned": [],
    }


def sample_lock() -> dict[str, Any]:
    """Build a lock document containing the advisory package.

    Returns:
        dict[str, Any]: Synthetic Composer lock document.
    """
    return {
        "packages": [],
        "packages-dev": [{"name": "example/package", "version": "1.0.0"}],
    }


def sample_npm_audit(fix_available: Any = False) -> dict[str, Any]:
    """Build an npm audit document with one synthetic advisory.

    Args:
        fix_available (Any): Synthetic npm fix-availability marker.

    Returns:
        dict[str, Any]: Synthetic npm audit document.
    """
    return {
        "vulnerabilities": {
            "elliptic": {
                "name": "elliptic",
                "via": [
                    {
                        "source": 1,
                        "url": "https://github.com/advisories/GHSA-1",
                    }
                ],
                "nodes": ["node_modules/elliptic"],
                "fixAvailable": fix_available,
            }
        }
    }


def sample_npm_lock() -> dict[str, Any]:
    """Build a lock document containing the synthetic npm package.

    Returns:
        dict[str, Any]: Synthetic npm lock document.
    """
    return {"packages": {"node_modules/elliptic": {"version": "6.6.1"}}}


def entry(
    ecosystem: str = "pip", package: str = "example", identifier: str = "GHSA-1"
) -> dict[str, str]:
    """Build a valid known-unfixed entry.

    Args:
        ecosystem (str): Dependency ecosystem.
        package (str): Package name.
        identifier (str): Advisory identifier.

    Returns:
        dict[str, str]: Known-unfixed entry with a synthetic issue reference.
    """
    return {"ecosystem": ecosystem, "package": package, "id": identifier, "issue": "#9"}


class CollectVulnerabilitiesTests(unittest.TestCase):
    """Normalize scanner output from all supported ecosystems."""

    def test_pip_flattening(self) -> None:
        """Pip findings retain package, version, advisory, fixes, and ecosystem."""
        records = audit.collect_vulnerabilities(
            sample_pip_audit([{"id": "GHSA-1", "fix_versions": ["1.0.1"]}])
        )
        self.assertEqual(1, len(records))
        self.assertEqual("pip", records[0]["ecosystem"])
        self.assertEqual("example", records[0]["package"])
        self.assertEqual("GHSA-1", records[0]["id"])
        self.assertEqual(["1.0.1"], records[0]["fix_versions"])

    def test_clean_pip_audit_yields_no_records(self) -> None:
        """A clean pip audit produces no findings."""
        self.assertEqual([], audit.collect_vulnerabilities(sample_pip_audit([])))

    def test_composer_advisory_joins_locked_version(self) -> None:
        """Composer findings use the remote advisory ID and locked version."""
        records = audit.collect_composer_vulnerabilities(
            sample_composer_audit(), sample_lock()
        )
        self.assertEqual(1, len(records))
        self.assertEqual("composer", records[0]["ecosystem"])
        self.assertEqual("example/package", records[0]["package"])
        self.assertEqual("1.0.0", records[0]["version"])
        self.assertEqual("GHSA-1", records[0]["id"])
        self.assertEqual("<1.0.1", records[0]["affected_versions"])

    def test_composer_advisory_requires_a_constraint(self) -> None:
        """Missing affected-version constraints fail closed."""
        document = sample_composer_audit()
        del document["advisories"]["example/package"][0]["affectedVersions"]
        with self.assertRaises(ValueError):
            audit.collect_composer_vulnerabilities(document, sample_lock())


class CollectNpmVulnerabilitiesTests(unittest.TestCase):
    """Normalize npm audit advisories without failing open."""

    def test_npm_advisory_joins_locked_version(self) -> None:
        """Npm findings retain the GHSA identity and locked version."""
        records = audit.collect_npm_vulnerabilities(
            sample_npm_audit(), sample_npm_lock()
        )
        self.assertEqual(1, len(records))
        self.assertEqual("npm", records[0]["ecosystem"])
        self.assertEqual("elliptic", records[0]["package"])
        self.assertEqual("6.6.1", records[0]["version"])
        self.assertEqual("GHSA-1", records[0]["id"])
        self.assertEqual([], records[0]["fix_versions"])

    def test_npm_string_references_do_not_duplicate_advisories(self) -> None:
        """Package references are normalized only through their advisory entry."""
        document = sample_npm_audit()
        document["vulnerabilities"]["browserify-sign"] = {
            "name": "browserify-sign",
            "via": ["elliptic"],
            "nodes": ["node_modules/browserify-sign"],
            "fixAvailable": False,
        }
        records = audit.collect_npm_vulnerabilities(document, sample_npm_lock())
        self.assertEqual(1, len(records))
        self.assertEqual("elliptic", records[0]["package"])

    def test_npm_fix_target_is_retained(self) -> None:
        """An npm fix object identifies the package and version to update."""
        records = audit.collect_npm_vulnerabilities(
            sample_npm_audit({"name": "example", "version": "2.0.0"}),
            sample_npm_lock(),
        )
        self.assertEqual(["example@2.0.0"], records[0]["fix_versions"])

    def test_npm_audit_without_advisory_details_fails_closed(self) -> None:
        """A vulnerability report without advisory details is not clean."""
        document = sample_npm_audit()
        document["vulnerabilities"]["elliptic"]["via"] = ["other-package"]
        with self.assertRaises(ValueError):
            audit.collect_npm_vulnerabilities(document, sample_npm_lock())


class LoadAllowlistTests(unittest.TestCase):
    """Validate known-unfixed state before using it."""

    def test_missing_file_means_empty_list(self) -> None:
        """A missing list is equivalent to no allowlisted findings."""
        with TemporaryDirectory() as directory:
            self.assertEqual([], audit.load_allowlist(Path(directory)))

    def test_valid_entries_are_loaded(self) -> None:
        """A complete entry retains its ecosystem and issue."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / audit.ALLOWLIST_FILE).write_text(
                json.dumps({"entries": [entry()]}), encoding="utf-8"
            )
            entries = audit.load_allowlist(root)
            self.assertEqual(1, len(entries))
            self.assertEqual("pip", entries[0]["ecosystem"])
            self.assertEqual("#9", entries[0]["issue"])

    def test_invalid_structure_fails(self) -> None:
        """A missing entries list is rejected."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / audit.ALLOWLIST_FILE).write_text(
                '{"no_entries": true}', encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                audit.load_allowlist(root)

    def test_missing_issue_or_ecosystem_fails(self) -> None:
        """Allowlist entries cannot omit their issue or ecosystem identity."""
        for incomplete in (
            {"package": "example", "id": "GHSA-1", "issue": "#9"},
            entry() | {"issue": ""},
        ):
            with self.subTest(entry=incomplete), TemporaryDirectory() as directory:
                root = Path(directory)
                (root / audit.ALLOWLIST_FILE).write_text(
                    json.dumps({"entries": [incomplete]}), encoding="utf-8"
                )
                with self.assertRaises(ValueError):
                    audit.load_allowlist(root)


class AuditErrorsTests(unittest.TestCase):
    """Evaluate findings against exact known-unfixed identities."""

    def test_unhandled_vulnerability_with_fix_fails(self) -> None:
        """A fixable finding must be updated rather than allowlisted."""
        vulns = [
            {
                "ecosystem": "pip",
                "package": "example",
                "version": "1.0.0",
                "id": "GHSA-1",
                "fix_versions": ["1.0.1"],
            }
        ]
        errors = audit.audit_errors(vulns, [])
        self.assertTrue(
            any(
                "unhandled vulnerability" in error and "bump the pin" in error
                for error in errors
            )
        )

    def test_unhandled_vulnerability_without_fix_requires_issue_and_entry(self) -> None:
        """An unfixed finding needs a security issue and known-unfixed entry."""
        vulns = [
            {
                "ecosystem": "pip",
                "package": "example",
                "version": "1.0.0",
                "id": "GHSA-1",
                "fix_versions": [],
            }
        ]
        errors = audit.audit_errors(vulns, [])
        self.assertTrue(any("security-labeled issue" in error for error in errors))

    def test_allowlisted_without_fix_passes(self) -> None:
        """An exact entry covers only a finding that still has no fix."""
        vulns = [
            {
                "ecosystem": "pip",
                "package": "example",
                "version": "1.0.0",
                "id": "GHSA-1",
                "fix_versions": [],
            }
        ]
        self.assertEqual([], audit.audit_errors(vulns, [entry()]))

    def test_allowlisted_with_fix_available_fails(self) -> None:
        """Fix availability invalidates an existing entry."""
        vulns = [
            {
                "ecosystem": "pip",
                "package": "example",
                "version": "1.0.0",
                "id": "GHSA-1",
                "fix_versions": ["1.0.1"],
            }
        ]
        errors = audit.audit_errors(vulns, [entry()])
        self.assertTrue(
            any("fix available" in error and "#9" in error for error in errors)
        )

    def test_other_ecosystem_does_not_match(self) -> None:
        """The same package and advisory in another ecosystem stays unhandled."""
        vulns = [
            {
                "ecosystem": "composer",
                "package": "example",
                "version": "1.0.0",
                "id": "GHSA-1",
                "fix_versions": [],
            }
        ]
        errors = audit.audit_errors(vulns, [entry(ecosystem="pip")])
        self.assertTrue(any("unhandled vulnerability" in error for error in errors))


class ComposerFixTests(unittest.TestCase):
    """Verify the Python-to-Semver helper boundary."""

    def test_helper_output_becomes_fix_versions(self) -> None:
        """A valid helper list is returned and the constraint reaches the helper."""
        record = {
            "package": "example/package",
            "version": "1.0.0",
            "affected_versions": "<1.0.1",
        }
        completed = subprocess.CompletedProcess(["php"], 0, '["1.0.1"]\n', "")
        with patch.object(audit, "run_process", return_value=completed) as run:
            fixed = audit.composer_fix_versions(
                record, ["1.0.0", "1.0.1"], Path("/repo")
            )
        self.assertEqual(["1.0.1"], fixed)
        command = run.call_args.args[0]
        self.assertIn("composer_fix_versions.php", command[1])
        self.assertIn("<1.0.1", command)

    def test_helper_failure_fails_closed(self) -> None:
        """A helper error is reported as evaluation failure."""
        record = {
            "package": "example/package",
            "version": "1.0.0",
            "affected_versions": "<1.0.1",
        }
        completed = subprocess.CompletedProcess(["php"], 2, "", "bad constraint")
        with patch.object(audit, "run_process", return_value=completed):
            with self.assertRaises(ValueError):
                audit.composer_fix_versions(record, ["1.0.1"], Path("/repo"))


class MainTests(unittest.TestCase):
    """Exercise the CLI with deterministic fake scanners."""

    def run_main(
        self,
        root: Path,
        files: list[str],
        pip_payload: str = '{"dependencies": []}',
        pip_code: int = 0,
        composer_payload: str = '{"advisories": []}',
        composer_code: int = 0,
        npm_payload: str = '{"vulnerabilities": {}}',
        npm_code: int = 0,
        versions: list[str] | None = None,
        fixed: list[str] | None = None,
    ) -> tuple[int, str]:
        """Run main with fake pip, Composer, metadata, and Semver helper results.

        Args:
            root (Path): Synthetic repository root.
            files (list[str]): Paths returned by git ls-files.
            pip_payload (str): Fake pip-audit JSON.
            pip_code (int): Fake pip-audit exit code.
            composer_payload (str): Fake Composer audit JSON.
            composer_code (int): Fake Composer audit exit code.
            npm_payload (str): Fake npm audit JSON.
            npm_code (int): Fake npm audit exit code.
            versions (list[str] | None): Available Composer releases.
            fixed (list[str] | None): Fixed releases returned by the helper.

        Returns:
            tuple[int, str]: Exit code and captured output.
        """

        def fake_run(
            command: list[str], root: Path, **kwargs: object
        ) -> subprocess.CompletedProcess[str]:
            if command[:2] == ["git", "ls-files"]:
                return subprocess.CompletedProcess(command, 0, "\n".join(files), "")
            if "pip_audit" in command:
                return subprocess.CompletedProcess(command, pip_code, pip_payload, "")
            if command[:2] == ["composer", "audit"]:
                return subprocess.CompletedProcess(
                    command, composer_code, composer_payload, ""
                )
            if command[:2] == ["npm", "audit"]:
                return subprocess.CompletedProcess(command, npm_code, npm_payload, "")
            if command[:2] == ["composer", "show"]:
                return subprocess.CompletedProcess(
                    command, 0, json.dumps({"versions": versions or []}), ""
                )
            if command[0] == "php":
                return subprocess.CompletedProcess(
                    command, 0, json.dumps(fixed or []), ""
                )
            raise AssertionError(f"Unexpected command: {command}")

        output = io.StringIO()
        with (
            patch.object(audit, "run_process", side_effect=fake_run),
            patch.object(audit, "REPO_ROOT", root),
            redirect_stdout(output),
        ):
            code = audit.main()
        return code, output.getvalue()

    def test_no_manifests_skips(self) -> None:
        """No supported manifest produces an explicit skip."""
        with TemporaryDirectory() as directory:
            code, output = self.run_main(Path(directory), [])
            self.assertEqual(0, code)
            self.assertIn("SKIP", output)

    def test_dual_clean_audit_passes(self) -> None:
        """Clean pip and Composer audits pass without metadata lookups."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements-ci.txt").write_text(
                "example==1.0.0\n", encoding="utf-8"
            )
            (root / "composer.lock").write_text(
                json.dumps(sample_lock()), encoding="utf-8"
            )
            code, output = self.run_main(root, ["requirements-ci.txt", "composer.lock"])
            self.assertEqual(0, code, output)
            self.assertIn("across pip, Composer and npm", output)

    def test_pip_vulnerability_fails(self) -> None:
        """An unhandled pip finding fails the combined gate."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            payload = json.dumps(
                sample_pip_audit([{"id": "GHSA-1", "fix_versions": ["1.0.1"]}])
            )
            code, output = self.run_main(
                root, ["requirements-ci.txt"], pip_payload=payload, pip_code=1
            )
            self.assertEqual(1, code)
            self.assertIn("unhandled vulnerability", output)

    def test_composer_unfixed_allowlist_passes(self) -> None:
        """A Composer finding with no fix passes only with its exact entry."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "composer.lock").write_text(
                json.dumps(sample_lock()), encoding="utf-8"
            )
            (root / audit.ALLOWLIST_FILE).write_text(
                json.dumps(
                    {
                        "entries": [
                            entry(ecosystem="composer", package="example/package")
                        ]
                    }
                ),
                encoding="utf-8",
            )
            code, output = self.run_main(
                root,
                ["composer.lock"],
                composer_payload=json.dumps(sample_composer_audit()),
                composer_code=1,
                versions=["1.0.0"],
                fixed=[],
            )
            self.assertEqual(0, code, output)

    def test_composer_fix_available_fails(self) -> None:
        """A newly available Composer fix is blocking without an update."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "composer.lock").write_text(
                json.dumps(sample_lock()), encoding="utf-8"
            )
            code, output = self.run_main(
                root,
                ["composer.lock"],
                composer_payload=json.dumps(sample_composer_audit()),
                composer_code=1,
                versions=["1.0.0", "1.0.1"],
                fixed=["1.0.1"],
            )
            self.assertEqual(1, code)
            self.assertIn("1.0.1", output)

    def test_npm_unfixed_allowlist_passes(self) -> None:
        """An npm finding with no fix passes only with its exact entry."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "package-lock.json").write_text(
                json.dumps(sample_npm_lock()), encoding="utf-8"
            )
            (root / audit.ALLOWLIST_FILE).write_text(
                json.dumps(
                    {
                        "entries": [
                            entry(
                                ecosystem="npm",
                                package="elliptic",
                                identifier="GHSA-1",
                            )
                        ]
                    }
                ),
                encoding="utf-8",
            )
            code, output = self.run_main(
                root,
                ["package-lock.json"],
                npm_payload=json.dumps(sample_npm_audit()),
                npm_code=1,
            )
            self.assertEqual(0, code, output)

    def test_npm_fix_available_fails(self) -> None:
        """An npm update marker blocks an unhandled finding."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "package-lock.json").write_text(
                json.dumps(sample_npm_lock()), encoding="utf-8"
            )
            code, output = self.run_main(
                root,
                ["package-lock.json"],
                npm_payload=json.dumps(sample_npm_audit(True)),
                npm_code=1,
            )
            self.assertEqual(1, code)
            self.assertIn("update available", output)

    def test_npm_scanner_failure_fails_closed(self) -> None:
        """Npm scanner infrastructure errors are not treated as clean."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "package-lock.json").write_text(
                json.dumps(sample_npm_lock()), encoding="utf-8"
            )
            code, _ = self.run_main(
                root, ["package-lock.json"], npm_code=2
            )
            self.assertEqual(2, code)

    def test_scanner_failure_fails_closed(self) -> None:
        """Scanner infrastructure errors are not treated as clean audits."""
        with TemporaryDirectory() as directory:
            code, _ = self.run_main(
                Path(directory), ["requirements-ci.txt"], pip_code=2
            )
            self.assertEqual(2, code)

    def test_malformed_scanner_output_fails_closed(self) -> None:
        """Malformed JSON is not treated as an empty audit."""
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "composer.lock").write_text(
                json.dumps(sample_lock()), encoding="utf-8"
            )
            code, _ = self.run_main(
                root, ["composer.lock"], composer_payload="not json"
            )
            self.assertEqual(2, code)


class RepositoryTests(unittest.TestCase):
    """Keep the live audit wired as a dedicated CI gate."""

    def test_real_audit_runs_as_dedicated_ci_gate(self) -> None:
        """CI provisions every locked ecosystem before invoking the audit."""
        workflow = (
            Path(__file__).resolve().parents[2]
            / ".github"
            / "workflows"
            / "eg-pipeline.yml"
        ).read_text(encoding="utf-8")
        self.assertIn(
            "python3 .github/workflows/tools/check_dependency_audit.py", workflow
        )
        self.assertIn("pip install -r requirements-ci.txt", workflow)
        self.assertIn(
            "composer install --no-interaction --no-progress --prefer-dist", workflow
        )
        self.assertIn("actions/setup-node@", workflow)
        self.assertIn('node-version: "24.13.0"', workflow)


if __name__ == "__main__":
    unittest.main()
