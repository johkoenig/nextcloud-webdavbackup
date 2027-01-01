# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Repository contracts for the EG 3.0 consumer migration."""

import json
import re
import unittest
from pathlib import Path
from typing import cast

import yaml

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = REPOSITORY_ROOT / ".github" / "workflows"


def load_workflow(name: str) -> dict[str, object]:
    """Load one workflow as a typed YAML mapping.

    Args:
        name (str): Workflow basename below .github/workflows.

    Returns:
        dict[str, object]: Parsed workflow document.

    Raises:
        ValueError: When the document is not a mapping.
    """
    document = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError(f"Workflow is not a mapping: {name}")
    return document


def triggers(document: dict[str, object]) -> dict[str, object]:
    """Return workflow triggers across YAML 1.1 and 1.2 key parsing.

    Args:
        document (dict[str, object]): Parsed workflow document.

    Returns:
        dict[str, object]: Trigger mapping.

    Raises:
        ValueError: When no trigger mapping exists.
    """
    mapping = cast(dict[object, object], document)
    value = mapping.get("on", mapping.get(True))
    if not isinstance(value, dict):
        raise ValueError("Workflow has no trigger mapping")
    return value


def jobs(document: dict[str, object]) -> dict[str, object]:
    """Return the workflow job mapping.

    Args:
        document (dict[str, object]): Parsed workflow document.

    Returns:
        dict[str, object]: Job mapping keyed by job ID.

    Raises:
        ValueError: When the jobs entry is not a mapping.
    """
    value = document.get("jobs")
    if not isinstance(value, dict):
        raise ValueError("Workflow has no jobs mapping")
    return value


def job_mapping(document: dict[str, object], job_id: str) -> dict[str, object]:
    """Return one job configuration mapping.

    Args:
        document (dict[str, object]): Parsed workflow document.
        job_id (str): Job identifier.

    Returns:
        dict[str, object]: Job configuration.

    Raises:
        ValueError: When the job is missing or not a mapping.
    """
    value = jobs(document).get(job_id)
    if not isinstance(value, dict):
        raise ValueError(f"Job is not a mapping: {job_id}")
    return value


def aggregate_step(document: dict[str, object], job_id: str) -> dict[str, object]:
    """Return the aggregate step invoking the event-aware gate.

    Args:
        document (dict[str, object]): Parsed workflow document.
        job_id (str): Aggregate job identifier.

    Returns:
        dict[str, object]: Step configuration.

    Raises:
        ValueError: When the aggregate gate step is absent or malformed.
    """
    steps = job_mapping(document, job_id).get("steps")
    if not isinstance(steps, list):
        raise ValueError(f"Aggregate job has no steps: {job_id}")
    for step in steps:
        if isinstance(step, dict) and str(step.get("run", "")).endswith(
            "check_aggregate_gate.py"
        ):
            return step
    raise ValueError(f"Aggregate gate step is missing: {job_id}")


class RepositoryContractTests(unittest.TestCase):
    """Keep consumer configuration, workflows, and documentation aligned.

    Attributes:
        REQUIRED_FILES (tuple[str, ...]): Consumer and pipeline files that must exist.
    """

    REQUIRED_FILES: tuple[str, ...] = (
        "LICENSE",
        "CONTRIBUTING.md",
        "AGENTS.md",
        "README.md",
        "AUTHORS.md",
        "THIRD-PARTY-LICENSES.md",
        "SECURITY.md",
        ".eg.yaml",
        "eg.schema.json",
        "known-unfixed.json",
        "composer.json",
        "composer.lock",
        "requirements-ci.txt",
        "tests/pipeline",
        ".github/CODEOWNERS",
        ".github/PULL_REQUEST_TEMPLATE.md",
        ".github/ISSUE_TEMPLATE",
        ".github/dependabot.yml",
        ".github/workflows/ci.yml",
        ".github/workflows/eg-pipeline.yml",
        ".github/workflows/eg-pr-metadata.yml",
        ".github/workflows/eg-issue-metadata.yaml",
        ".github/workflows/eg-release-tag.yml",
        ".github/workflows/nextcloud.yml",
        ".github/workflows/guidelines-watch.yml",
    )

    def test_required_files_exist(self) -> None:
        """Required consumer and pipeline files exist."""
        for relative in self.REQUIRED_FILES:
            with self.subTest(file=relative):
                self.assertTrue(
                    (REPOSITORY_ROOT / relative).exists(),
                    f"missing required file: {relative}",
                )

    def test_dependabot_covers_every_ecosystem_weekly_and_grouped(self) -> None:
        """All dependency ecosystems update weekly with majors outside the group."""
        config = yaml.safe_load(
            (REPOSITORY_ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
        )
        updates = config.get("updates", [])
        by_ecosystem = {update.get("package-ecosystem"): update for update in updates}
        self.assertEqual(
            {"github-actions", "composer", "docker", "npm", "pip"}, set(by_ecosystem)
        )
        for ecosystem, update in by_ecosystem.items():
            with self.subTest(ecosystem=ecosystem):
                self.assertEqual("weekly", update.get("schedule", {}).get("interval"))
                group = update.get("groups", {}).get("minor-patch", {})
                self.assertEqual(["minor", "patch"], group.get("update-types"))

    def test_pull_request_template_uses_refs_only(self) -> None:
        """The public PR template requires Refs and no auto-close reference."""
        template = (REPOSITORY_ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("Refs #<issue-number>", template)
        self.assertIsNone(
            re.search(r"\b(?:closes?|fixes?|resolves?)\s+#\d+", template, re.IGNORECASE)
        )
        self.assertIn("Agent-only details", template)

    def test_issue_templates_set_independent_type_and_label(self) -> None:
        """Issue templates declare native types and labels independently."""
        expected = {
            "bug_report.md": ("Bug", ["bug"], "Report a bug"),
            "feature_request.md": ("Feature", ["enhancement"], "Suggest a feature"),
            "documentation_task.md": (
                "Task",
                ["documentation"],
                "Plan a documentation-only task",
            ),
        }
        for filename, (issue_type, labels, description) in expected.items():
            with self.subTest(filename=filename):
                text = (
                    REPOSITORY_ROOT / ".github" / "ISSUE_TEMPLATE" / filename
                ).read_text(encoding="utf-8")
                frontmatter = yaml.safe_load(text.split("---", 2)[1])
                self.assertEqual(issue_type, frontmatter.get("type"))
                self.assertEqual(labels, frontmatter.get("labels"))
                self.assertEqual(description, frontmatter.get("description"))

    def test_metadata_workflow_event_matrix_is_dedicated(self) -> None:
        """PR metadata has its own workflow and issue triage has independent events."""
        metadata_text = (WORKFLOWS / "eg-pr-metadata.yml").read_text(encoding="utf-8")
        self.assertIn("name: EG PR Metadata", metadata_text)
        self.assertIn(
            "types: [opened, synchronize, reopened, labeled, unlabeled]", metadata_text
        )
        self.assertIn(
            "run: python3 .github/workflows/tools/check_item_metadata.py", metadata_text
        )
        self.assertIn(
            "run: python3 .github/workflows/tools/check_pr_issue_ref.py", metadata_text
        )
        self.assertIn("ITEM_SETTLE_DELAY_SECONDS", metadata_text)
        issue_text = (WORKFLOWS / "eg-issue-metadata.yaml").read_text(encoding="utf-8")
        self.assertIn("name: EG Issue Metadata", issue_text)
        self.assertIn(
            "types: [opened, edited, labeled, unlabeled, typed, untyped]", issue_text
        )
        self.assertIn("EVENT_ACTION", issue_text)
        self.assertIn("TRIAGE_DELAY_SECONDS", issue_text)
        self.assertIn(
            "run: python3 .github/workflows/tools/issue_triage_bot.py", issue_text
        )
        full_pipeline = (WORKFLOWS / "eg-pipeline.yml").read_text(encoding="utf-8")
        self.assertNotIn("check_item_metadata.py", full_pipeline)
        self.assertNotIn("check_pr_issue_ref.py", full_pipeline)

    def test_label_events_trigger_only_pr_metadata(self) -> None:
        """Label events never rerun full quality or product workflows."""
        paths = sorted(WORKFLOWS.glob("*.yml")) + sorted(WORKFLOWS.glob("*.yaml"))
        for path in paths:
            with self.subTest(workflow=path.name):
                document = load_workflow(path.name)
                pull_request = triggers(document).get("pull_request")
                types = (
                    pull_request.get("types")
                    if isinstance(pull_request, dict)
                    else None
                )
                if path.name == "eg-pr-metadata.yml":
                    if not isinstance(types, list):
                        self.fail("PR metadata trigger types are not a list")
                    self.assertIn("labeled", types)
                    self.assertIn("unlabeled", types)
                elif isinstance(types, list):
                    self.assertNotIn("labeled", types)
                    self.assertNotIn("unlabeled", types)

    def test_pipeline_job_names_carry_rule_identifiers(self) -> None:
        """Every EG pipeline job name starts with its primary rule identifier."""
        document = load_workflow("eg-pipeline.yml")
        for job_id, job in jobs(document).items():
            with self.subTest(job=job_id):
                self.assertIsInstance(job, dict)
                name = job.get("name", "") if isinstance(job, dict) else ""
                self.assertRegex(str(name), r"^[A-Z]{3}-\d{2}: ")

    def test_third_party_license_job_installs_its_pinned_toolchain(self) -> None:
        """The YAML-reading license check installs its pinned Python dependencies."""
        document = load_workflow("eg-pipeline.yml")
        steps = job_mapping(document, "third-party-licenses").get("steps")
        self.assertIsInstance(steps, list)
        if not isinstance(steps, list):
            self.fail("Third-party license steps are not a list")
        commands = [
            str(step.get("run", "")) for step in steps if isinstance(step, dict)
        ]
        install = commands.index("pip install -r requirements-ci.txt")
        check = commands.index(
            "python3 .github/workflows/tools/check_third_party_licenses.py"
        )
        self.assertLess(install, check)

    def test_aggregate_gates_cover_every_job_and_match_skip_allowlists(self) -> None:
        """Every aggregate covers all jobs and allowlists only actual PR-only jobs."""
        aggregates = {
            "eg-pipeline.yml": ("eg", "DEV-50: all checks are green before merge"),
            "eg-pr-metadata.yml": (
                "metadata",
                "DEV-50: metadata checks are green before merge",
            ),
            "ci.yml": ("ci", "product: coding checks are green before merge"),
            "nextcloud.yml": (
                "nextcloud",
                "product: Nextcloud suites are green before merge",
            ),
        }
        for filename, (aggregate_id, expected_name) in aggregates.items():
            with self.subTest(workflow=filename):
                document = load_workflow(filename)
                all_jobs = jobs(document)
                aggregate = job_mapping(document, aggregate_id)
                self.assertEqual(expected_name, aggregate.get("name"))
                self.assertEqual("always()", aggregate.get("if"))
                needs = aggregate.get("needs")
                if not isinstance(needs, list):
                    self.fail("Aggregate needs are not a list")
                self.assertEqual(set(all_jobs) - {aggregate_id}, set(needs))
                pull_request_only = {
                    job_id
                    for job_id, job in all_jobs.items()
                    if isinstance(job, dict)
                    and job.get("if") == "github.event_name == 'pull_request'"
                }
                step = aggregate_step(document, aggregate_id)
                environment = step.get("env")
                self.assertIsInstance(environment, dict)
                if not isinstance(environment, dict):
                    self.fail("Aggregate environment is not a mapping")
                self.assertEqual(
                    "${{ github.event_name }}", environment.get("EVENT_NAME")
                )
                raw_allowlist = environment.get("PR_ONLY_JOB_IDS", "")
                self.assertIsInstance(raw_allowlist, str)
                allowlist = {
                    item.strip()
                    for item in str(raw_allowlist).split(",")
                    if item.strip()
                }
                self.assertEqual(pull_request_only, allowlist)
        metadata = load_workflow("eg-pr-metadata.yml")
        self.assertNotIn("push", triggers(metadata))

    def test_release_workflow_requires_explicit_owner_dispatch(self) -> None:
        """Releases never trigger automatically and finalize only exact commits."""
        document = load_workflow("eg-release-tag.yml")
        trigger = triggers(document)
        self.assertIn("workflow_dispatch", trigger)
        self.assertNotIn("push", trigger)
        self.assertNotIn("pull_request", trigger)
        dispatch = trigger["workflow_dispatch"]
        self.assertIsInstance(dispatch, dict)
        if not isinstance(dispatch, dict):
            self.fail("workflow_dispatch is not a mapping")
        inputs = dispatch.get("inputs")
        self.assertIsInstance(inputs, dict)
        if not isinstance(inputs, dict):
            self.fail("workflow_dispatch inputs are not a mapping")
        self.assertEqual({"tag", "commit", "release_id"}, set(inputs))
        text = (WORKFLOWS / "eg-release-tag.yml").read_text(encoding="utf-8")
        self.assertIn("release_tag.py wait-ci", text)
        self.assertIn("release_tag.py finalize", text)
        self.assertNotIn("--automatic", text)

    def test_pipeline_tests_are_exclusive_to_pipeline_directory(self) -> None:
        """Optional pipeline-script tests live only below tests/pipeline/."""
        tests_dir = REPOSITORY_ROOT / "tests" / "pipeline"
        self.assertTrue(tests_dir.is_dir())
        self.assertTrue(list(tests_dir.glob("test_*.py")))
        self.assertEqual([], sorted((REPOSITORY_ROOT / "tests").glob("test_*.py")))
        self.assertEqual([], sorted((REPOSITORY_ROOT / ".github").rglob("test_*.py")))

    def test_layout_and_package_rationale_is_explicit(self) -> None:
        """The ADR carries the exact layout, package, and scope rationale."""
        adr = (
            REPOSITORY_ROOT
            / "docs"
            / "adr"
            / "0011-layered-architecture-and-fail-closed-config.md"
        ).read_text(encoding="utf-8")
        for phrase in (
            "repository layout contract is explicit",
            "product domain namespaces",
            "Python pipeline assistants use",
            "namespace/package contract",
            "Accompanying code is excluded from productive-code contracts",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, adr)

    def test_redis_test_service_stays_on_the_bsd_line(self) -> None:
        """The moving Redis 7 tag cannot silently reintroduce RSALv2 or SSPLv1."""
        expected = "redis:7.2-alpine@sha256:2f66de68111e64c3927859f158f8e666066dae2b97d9f82770a6f37a5aa1c335"
        compose_root = REPOSITORY_ROOT / "build" / "test-instance"
        self.assertFalse((compose_root / "docker-compose.yml").exists())
        for filename in ("docker-compose.nc34.yml", "docker-compose.nc35.yml"):
            with self.subTest(filename=filename):
                compose = (compose_root / filename).read_text(encoding="utf-8")
                self.assertIn(expected, compose)
                self.assertNotIn("redis:7-alpine", compose)

    def test_pipeline_helpers_are_python_with_narrow_php_exceptions(self) -> None:
        """PHP remains limited to AST contracts and Composer constraint semantics."""
        tools = WORKFLOWS / "tools"
        allowed_entrypoints = {
            "check_php_contracts.php",
            "composer_fix_versions.php",
        }
        php_files = {
            str(path.relative_to(tools)) for path in tools.rglob("*.php")
        }
        self.assertTrue(allowed_entrypoints <= php_files)
        for relative in sorted(php_files - allowed_entrypoints):
            with self.subTest(file=relative):
                self.assertEqual("PhpContract", Path(relative).parts[0])
        adr = (
            REPOSITORY_ROOT
            / "docs"
            / "adr"
            / "0011-layered-architecture-and-fail-closed-config.md"
        ).read_text(encoding="utf-8")
        normalized_adr = " ".join(adr.split())
        self.assertIn("PHP remains only", normalized_adr)
        self.assertIn("Composer constraint semantics", normalized_adr)

    def test_local_docker_copies_all_runtime_app_directories(self) -> None:
        """Local provisioning includes the icon and every other runtime asset."""
        compose_root = REPOSITORY_ROOT / "build" / "test-instance" / "local-docker"
        required_directories = ("appinfo", "lib", "templates", "js", "css", "img")
        for filename in ("docker-compose.nc34.yml", "docker-compose.nc35.yml"):
            compose = (compose_root / filename).read_text(encoding="utf-8")
            normalized_compose = compose.replace("\\\r\n", " ").replace("\\\n", " ")
            copy_commands = [
                line.strip()
                for line in normalized_compose.splitlines()
                if "cp -a " in line and '"$$src/' in line
            ]
            self.assertTrue(copy_commands, filename)
            for directory in required_directories:
                with self.subTest(filename=filename, directory=directory):
                    self.assertTrue(
                        any(
                            f'"$$src/{directory}"' in command
                            for command in copy_commands
                        ),
                        f"{filename} does not copy {directory}",
                    )

    def test_app_icon_is_monochrome(self) -> None:
        """The app icon uses only black and white instead of the old blue badge."""
        icon = (REPOSITORY_ROOT / "img" / "app.svg").read_text(encoding="utf-8")
        self.assertEqual({"#000", "#fff"}, set(re.findall(r"#[0-9A-Fa-f]+", icon)))
        self.assertNotIn("#0082c9", icon)

    def test_engineering_guidelines_inventory_has_one_current_row(self) -> None:
        """The adapted-source inventory has one row derived from the EG 3.0 tag."""
        inventory = (REPOSITORY_ROOT / "THIRD-PARTY-LICENSES.md").read_text(
            encoding="utf-8"
        )
        rows = [
            line
            for line in inventory.splitlines()
            if line.startswith("| engineering-guidelines |")
        ]
        self.assertEqual(1, len(rows))
        self.assertIn("| engineering-guidelines | 3.0.0 | MIT |", rows[0])
        self.assertIn("/tree/v3.0.0/rules", rows[0])

    def test_strict_php_analysis_uses_compatible_dependencies(self) -> None:
        """PHPStan strict analysis replaces the OSL-transitive Psalm toolchain."""
        composer = json.loads(
            (REPOSITORY_ROOT / "composer.json").read_text(encoding="utf-8")
        )
        require_dev = composer.get("require-dev", {})
        self.assertEqual("2.4.1", require_dev.get("phpstan/phpstan"))
        self.assertEqual("2.1.3", require_dev.get("phpstan/phpstan-strict-rules"))
        self.assertNotIn("vimeo/psalm", require_dev)
        lock = json.loads(
            (REPOSITORY_ROOT / "composer.lock").read_text(encoding="utf-8")
        )
        packages = lock.get("packages", []) + lock.get("packages-dev", [])
        self.assertNotIn(
            "netresearch/jsonmapper", {package.get("name") for package in packages}
        )
        for package in packages:
            with self.subTest(package=package.get("name")):
                self.assertTrue(package.get("license"))
                self.assertNotIn("OSL-3.0", package.get("license", []))
                source = package.get("source") or package.get("dist") or {}
                self.assertTrue(source.get("url"))
        config = (REPOSITORY_ROOT / "phpstan.neon").read_text(encoding="utf-8")
        self.assertIn("vendor/phpstan/phpstan-strict-rules/rules.neon", config)
        self.assertIn("level: max", config)
        self.assertIn("phpVersion: 80316", config)
        workflow = (WORKFLOWS / "eg-pipeline.yml").read_text(encoding="utf-8")
        self.assertIn("vendor/bin/phpstan analyse --no-progress", workflow)
        self.assertFalse((REPOSITORY_ROOT / "psalm.xml").exists())

    def test_final_pin_is_eg_3_without_deviations_or_catalog(self) -> None:
        """The authoritative config enforces EG 3.0 without a duplicated catalog."""
        self.assertFalse((REPOSITORY_ROOT / "eg-rules.json").exists())
        config = yaml.safe_load(
            (REPOSITORY_ROOT / ".eg.yaml").read_text(encoding="utf-8")
        )
        self.assertEqual("3.0.0", config.get("guidelines_version"))
        self.assertEqual([], config.get("deviations"))
        self.assertEqual(
            {"file": "appinfo/info.xml", "selector": "/info/version"},
            config.get("project_version_source"),
        )


if __name__ == "__main__":
    unittest.main()
