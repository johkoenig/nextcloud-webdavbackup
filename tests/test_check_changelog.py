# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Tests for the changelog structure and EG-DOC-41 entry checks."""

import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import check_changelog

DEV_VERSION = "2.2.0-dev.0"
FINAL_VERSION = "2.2.0"
PEP440_DEV_VERSION = "2.2.0.dev0"

VALID = """# Changelog

## [Unreleased]

### Added

### Changed

### Deprecated

### Removed

### Fixed

### Security

## [1.1.0] - 2026-12-21

### Added

- Something ([#1](https://example.com/issues/1))

## [1.0.0] - 2026-12-19

### Added

- Initial release ([#2](https://example.com/issues/2))

[1.1.0]: https://example.com/releases/tag/v1.1.0
[1.0.0]: https://example.com/releases/tag/v1.0.0
"""

RELEASE_TOP = """# Changelog

## [2.2.0] - 2026-12-28

### Added

- Something ([#1](https://example.com/issues/1))

## [1.1.0] - 2026-12-21

### Added

- Something ([#1](https://example.com/issues/1))

[2.2.0]: https://example.com/releases/tag/v2.2.0
[1.1.0]: https://example.com/releases/tag/v1.1.0
"""

ISSUE_URL = "https://example.com/issues/5"


def errors_for_entry(entry: str, heading: str = "## [Unreleased]") -> list[str]:
    """Return entry errors for one synthetic entry.

    Args:
        entry (str): Synthetic Markdown entry without a trailing newline.
        heading (str): Release or Unreleased heading under which to place it.

    Returns:
        list[str]: Entry errors produced by the checker.
    """
    return check_changelog.entry_errors(f"{heading}\n\n### Added\n\n{entry}\n")


def make_eg_repo(tmp: Path, config_extra: str = "") -> Path:
    """Create a minimal EG repository root with .eg.yaml.

    Args:
        tmp (Path): Temporary directory to populate.
        config_extra (str): Additional YAML lines for .eg.yaml.

    Returns:
        Path: The populated temporary repository root.
    """
    config = (
        "guidelines_version: 2.1.0\n"
        "guidelines_repository: https://example.com/eg\n"
        "schema_version: 1\n"
        f"{config_extra}"
        "deviations: []\n"
    )
    (tmp / ".eg.yaml").write_text(config, encoding="utf-8")
    return tmp


def make_source_repo(
    tmp: Path, source_file: str, source_content: str, selector: str
) -> Path:
    """Create a repository root with a declared project_version_source.

    Args:
        tmp (Path): Temporary directory to populate.
        source_file (str): Relative path of the version source file.
        source_content (str): Content of the version source file.
        selector (str): Selector for the version value.

    Returns:
        Path: The populated temporary repository root.
    """
    config = (
        "guidelines_version: 2.1.0\n"
        "guidelines_repository: https://example.com/eg\n"
        "schema_version: 1\n"
        "project_version_source:\n"
        f"  file: {source_file}\n"
        f"  selector: {selector}\n"
        "deviations: []\n"
    )
    (tmp / ".eg.yaml").write_text(config, encoding="utf-8")
    source_path = tmp / source_file
    source_path.parent.mkdir(parents=True, exist_ok=True)
    source_path.write_text(source_content, encoding="utf-8")
    return tmp


class ChangelogTests(unittest.TestCase):
    """Exercise the Keep-a-Changelog structure and entry contracts."""

    def test_valid_changelog_passes(self) -> None:
        """A well-formed dev changelog is accepted."""
        self.assertEqual([], check_changelog.changelog_errors(VALID, DEV_VERSION))

    def test_missing_unreleased_fails(self) -> None:
        """A dev changelog without an Unreleased heading at the top is reported."""
        content = VALID.replace("## [Unreleased]", "## [1.2.0] - 2026-12-22", 1)
        errors = check_changelog.changelog_errors(content, DEV_VERSION)
        self.assertTrue(any("Unreleased" in error for error in errors))

    def test_missing_category_fails(self) -> None:
        """An Unreleased section without all six categories is reported."""
        content = VALID.replace("### Security\n", "", 1)
        errors = check_changelog.changelog_errors(content, DEV_VERSION)
        self.assertTrue(any("Security" in error for error in errors))

    def test_versions_not_newest_first_fails(self) -> None:
        """Release sections out of order are reported."""
        content = VALID.replace("## [1.1.0] - 2026-12-21", "## [0.9.0] - 2026-12-21", 1)
        errors = check_changelog.changelog_errors(content, DEV_VERSION)
        self.assertTrue(any("newest first" in error for error in errors))

    def test_repository_changelog_passes(self) -> None:
        """The repository's own changelog satisfies the complete entry contract."""
        repo_root = Path(__file__).resolve().parents[1]
        changelog_path = repo_root / check_changelog.CHANGELOG
        with open(changelog_path, encoding="utf-8") as changelog_file:
            content = changelog_file.read()
        current_version = check_changelog._resolve_project_version(repo_root)
        self.assertEqual([], check_changelog.changelog_errors(content, current_version))

    def with_section(self, section: str) -> str:
        """Insert a release section into the valid synthetic changelog.

        Args:
            section (str): Release section text to insert ahead of 1.1.0.

        Returns:
            str: The VALID changelog content with the additional section.
        """
        return VALID.replace(
            "## [1.1.0] - 2026-12-21", section + "\n## [1.1.0] - 2026-12-21", 1
        )

    def test_compliant_entry_in_release_passes(self) -> None:
        """A one-line entry with a final ticket link passes in a release."""
        section = (
            f"## [1.3.0] - 2026-12-22\n\n### Added\n\n- Feature ([#5]({ISSUE_URL}))\n"
        )
        self.assertEqual(
            [],
            check_changelog.changelog_errors(self.with_section(section), DEV_VERSION),
        )

    def test_continuation_line_fails(self) -> None:
        """An indented continuation line is a physical-line violation."""
        section = (
            "## [1.3.0] - 2026-12-22\n\n### Added\n\n- A feature that wraps\n"
            f"  onto another source line ([#5]({ISSUE_URL}))\n"
        )
        errors = check_changelog.changelog_errors(
            self.with_section(section), DEV_VERSION
        )
        self.assertTrue(any("one physical" in error for error in errors))

    def test_unindented_lazy_continuation_fails(self) -> None:
        """CommonMark lazy continuation lines still violate the one-line rule."""
        entry = f"- Fixed parser ([#5]({ISSUE_URL}))\ntrailing text on next source line"
        errors = errors_for_entry(entry)
        self.assertTrue(any("one physical" in error for error in errors))
        self.assertTrue(any("after the final" in error for error in errors))

    def test_continuation_after_blank_line_fails(self) -> None:
        """A blank line does not make an indented continuation permissible."""
        section = (
            "## [1.3.0] - 2026-12-22\n\n### Added\n\n- A feature that wraps\n\n"
            f"  onto another source line ([#5]({ISSUE_URL}))\n"
        )
        errors = check_changelog.changelog_errors(
            self.with_section(section), DEV_VERSION
        )
        self.assertTrue(any("one physical" in error for error in errors))

    def test_continuation_after_multiple_blank_lines_fails(self) -> None:
        """Any number of blank lines does not hide an indented continuation."""
        section = (
            "## [1.3.0] - 2026-12-22\n\n### Added\n\n- A feature that wraps\n\n\n"
            f"  onto another source line ([#5]({ISSUE_URL}))\n"
        )
        errors = check_changelog.changelog_errors(
            self.with_section(section), DEV_VERSION
        )
        self.assertTrue(any("one physical" in error for error in errors))

    def test_old_release_continuation_line_fails(self) -> None:
        """The oldest release is checked just like every newer release."""
        content = VALID.replace(
            "- Initial release ([#2](https://example.com/issues/2))",
            "- Initial release\n  continued ([#2](https://example.com/issues/2))",
            1,
        )
        errors = check_changelog.changelog_errors(content, DEV_VERSION)
        self.assertTrue(any("one physical" in error for error in errors))

    def test_old_release_without_final_link_fails(self) -> None:
        """Old releases no longer receive a link exemption."""
        content = VALID.replace(
            "- Initial release ([#2](https://example.com/issues/2))",
            "- Initial release",
            1,
        )
        errors = check_changelog.changelog_errors(content, DEV_VERSION)
        self.assertTrue(
            any(
                "final Markdown ticket or pull request link" in error
                for error in errors
            )
        )

    def test_unreleased_entry_without_ticket_fails(self) -> None:
        """An Unreleased entry without a ticket reference is reported."""
        errors = errors_for_entry("- Unreleased feature without ref")
        self.assertTrue(any("ticket" in error for error in errors))

    def test_earlier_links_are_allowed(self) -> None:
        """A final ticket link may follow an earlier non-ticket link."""
        entry = f"- See [the guide](https://example.com/guide) and the feature ([#5]({ISSUE_URL}))"
        self.assertEqual([], errors_for_entry(entry))

    def test_multiple_links_in_final_parentheses_pass(self) -> None:
        """Several ticket links can share the final outer parentheses."""
        entry = "- Initial release ([#2](https://example.com/issues/2), [#5](https://example.com/issues/5))"
        self.assertEqual([], errors_for_entry(entry))

    def test_pull_request_link_passes(self) -> None:
        """A pull request destination satisfies the final-link requirement."""
        entry = "- Feature ([#5](https://example.com/pull/5))"
        self.assertEqual([], errors_for_entry(entry))

    def test_relative_ticket_link_with_title_passes(self) -> None:
        """Relative ticket destinations and optional link titles remain valid Markdown links."""
        entry = '- Feature ([#5](issues/5 "Ticket"))'
        self.assertEqual([], errors_for_entry(entry))

    def test_non_ticket_final_link_fails(self) -> None:
        """A link to an unrelated destination is not a ticket or PR link."""
        errors = errors_for_entry("- Feature ([#5](https://example.com/other/5))")
        self.assertTrue(any("ticket or pull request" in error for error in errors))

    def test_missing_final_link_fails(self) -> None:
        """An earlier ticket link does not replace the required final link."""
        errors = errors_for_entry(
            "- See [#5](https://example.com/issues/5) for details"
        )
        self.assertTrue(
            any(
                "final Markdown ticket or pull request link" in error
                for error in errors
            )
        )

    def test_trailing_text_after_final_link_fails(self) -> None:
        """Visible text may not follow the final link."""
        errors = errors_for_entry(f"- Feature ([#5]({ISSUE_URL})) trailing")
        self.assertTrue(any("after the final" in error for error in errors))

    def test_trailing_punctuation_after_final_link_fails(self) -> None:
        """Punctuation outside the final link's outer closing bracket fails."""
        errors = errors_for_entry(f"- Feature ([#5]({ISSUE_URL})).")
        self.assertTrue(any("after the final" in error for error in errors))

    def test_unwrapped_trailing_parenthesis_fails(self) -> None:
        """A closing parenthesis without an outer opening parenthesis is trailing punctuation."""
        errors = errors_for_entry(f"- Feature [#5]({ISSUE_URL}))")
        self.assertTrue(any("after the final" in error for error in errors))

    def test_visible_length_140_passes_and_141_fails(self) -> None:
        """The visible-source budget has an exact inclusive 140-point boundary."""
        entry_140 = f"- {'x' * 129} ([#5]({ISSUE_URL}))"
        entry_141 = f"- {'x' * 130} ([#5]({ISSUE_URL}))"
        self.assertEqual(140, check_changelog.visible_source_length(entry_140))
        self.assertEqual(141, check_changelog.visible_source_length(entry_141))
        self.assertEqual([], errors_for_entry(entry_140))
        self.assertTrue(any("141" in error for error in errors_for_entry(entry_141)))

    def test_unicode_code_points_not_utf8_bytes(self) -> None:
        """One non-ASCII code point counts once rather than by its UTF-8 width."""
        ascii_entry = f"- x ([#5]({ISSUE_URL}))"
        unicode_entry = f"- 😀 ([#5]({ISSUE_URL}))"
        self.assertEqual(12, check_changelog.visible_source_length(unicode_entry))
        self.assertEqual(
            check_changelog.visible_source_length(ascii_entry),
            check_changelog.visible_source_length(unicode_entry),
        )
        self.assertGreater(
            len(unicode_entry.encode("utf-8")), len(ascii_entry.encode("utf-8"))
        )

    def test_code_span_underscores_count(self) -> None:
        """Backticks disappear but underscores in code identifiers remain visible."""
        coded = f"- `foo_bar` ([#5]({ISSUE_URL}))"
        plain = f"- foo_bar ([#5]({ISSUE_URL}))"
        without_underscore = f"- foobar ([#5]({ISSUE_URL}))"
        self.assertEqual(
            check_changelog.visible_source_length(plain),
            check_changelog.visible_source_length(coded),
        )
        self.assertEqual(
            check_changelog.visible_source_length(without_underscore) + 1,
            check_changelog.visible_source_length(coded),
        )

    def test_emphasis_markers_are_not_counted(self) -> None:
        """Emphasis delimiters are excluded while their visible content remains."""
        emphasized = f"- *foo* _bar_ ~~baz~~ ([#5]({ISSUE_URL}))"
        nested = f"- *foo **bar** baz* ([#5]({ISSUE_URL}))"
        plain = f"- foo bar baz ([#5]({ISSUE_URL}))"
        self.assertEqual(
            check_changelog.visible_source_length(plain),
            check_changelog.visible_source_length(emphasized),
        )
        self.assertEqual(
            check_changelog.visible_source_length(plain),
            check_changelog.visible_source_length(nested),
        )

    def test_literal_emphasis_characters_count(self) -> None:
        """Unpaired or literal marker characters remain part of the visible budget."""
        cases = (
            (f"- 2 * 3 = 6 ([#5]({ISSUE_URL}))", 20),
            (f"- a ~ b ([#5]({ISSUE_URL}))", 16),
            (f"- _private ([#5]({ISSUE_URL}))", 19),
        )
        for entry, expected in cases:
            with self.subTest(entry=entry):
                self.assertEqual(expected, check_changelog.visible_source_length(entry))

    def test_link_brackets_and_parentheses_count(self) -> None:
        """Retained visible delimiters count even though the URL does not."""
        wrapped = f"- Feature ([#5]({ISSUE_URL}))"
        unwrapped = f"- Feature [#5]({ISSUE_URL})"
        self.assertEqual(
            check_changelog.visible_source_length(unwrapped) + 2,
            check_changelog.visible_source_length(wrapped),
        )

    def test_long_invisible_url_does_not_consume_budget(self) -> None:
        """A raw source line over 160 characters can still have a compliant visible length."""
        long_url = "https://example.com/" + "x" * 300 + "/issues/5"
        entry = f"- Feature ([#5]({long_url}))"
        self.assertGreater(len(entry), 160)
        self.assertLessEqual(check_changelog.visible_source_length(entry), 140)
        self.assertEqual([], errors_for_entry(entry))


class TopSectionStateMatrixTests(unittest.TestCase):
    """Exercise the dev/release top-section contract from EG-DOC-41."""

    def test_dev_state_unreleased_at_top_passes(self) -> None:
        """Dev version with Unreleased at top and all six categories passes."""
        self.assertEqual([], check_changelog.changelog_errors(VALID, DEV_VERSION))

    def test_pep440_dev_state_unreleased_at_top_passes(self) -> None:
        """PEP 440 non-final version (2.2.0.dev0) also requires Unreleased at top."""
        self.assertEqual(
            [], check_changelog.changelog_errors(VALID, PEP440_DEV_VERSION)
        )

    def test_dev_state_missing_unreleased_fails(self) -> None:
        """Dev version with a dated release at top instead of Unreleased fails."""
        content = VALID.replace("## [Unreleased]", "## [2.2.0] - 2026-12-28", 1)
        errors = check_changelog.changelog_errors(content, DEV_VERSION)
        self.assertTrue(
            any("dev state" in error and "Unreleased" in error for error in errors)
        )

    def test_dev_state_unreleased_below_top_fails(self) -> None:
        """Dev version with Unreleased below a release section fails."""
        content = VALID.replace("## [Unreleased]\n", "", 1)
        content = content.replace(
            "## [1.0.0] - 2026-12-19",
            "## [Unreleased]\n\n### Added\n\n## [1.0.0] - 2026-12-19",
            1,
        )
        errors = check_changelog.changelog_errors(content, DEV_VERSION)
        self.assertTrue(any("only at the top" in error for error in errors))

    def test_dev_state_missing_category_fails(self) -> None:
        """Dev version with Unreleased at top but a missing category fails."""
        content = VALID.replace("### Security\n", "", 1)
        errors = check_changelog.changelog_errors(content, DEV_VERSION)
        self.assertTrue(any("Security" in error for error in errors))

    def test_release_state_matching_dated_top_passes(self) -> None:
        """Final version with matching dated top section and no Unreleased passes."""
        self.assertEqual(
            [], check_changelog.changelog_errors(RELEASE_TOP, FINAL_VERSION)
        )

    def test_release_state_unreleased_at_top_fails(self) -> None:
        """Final version with Unreleased at top fails."""
        errors = check_changelog.changelog_errors(VALID, FINAL_VERSION)
        self.assertTrue(
            any("not allowed in release state" in error for error in errors)
        )

    def test_release_state_unreleased_below_top_fails(self) -> None:
        """Final version with Unreleased below the top release section fails."""
        content = RELEASE_TOP.replace(
            "## [1.1.0] - 2026-12-21",
            "## [Unreleased]\n\n### Added\n\n## [1.1.0] - 2026-12-21",
            1,
        )
        errors = check_changelog.changelog_errors(content, FINAL_VERSION)
        self.assertTrue(
            any("not allowed in release state" in error for error in errors)
        )

    def test_release_state_version_mismatch_fails(self) -> None:
        """Final version with a top section of a different version fails."""
        content = RELEASE_TOP.replace(
            "## [2.2.0] - 2026-12-28", "## [2.1.0] - 2026-12-28", 1
        )
        errors = check_changelog.changelog_errors(content, FINAL_VERSION)
        self.assertTrue(any("does not match" in error for error in errors))

    def test_release_state_undated_top_fails(self) -> None:
        """Final version with an undated top release section fails."""
        content = RELEASE_TOP.replace("## [2.2.0] - 2026-12-28", "## [2.2.0]", 1)
        errors = check_changelog.changelog_errors(content, FINAL_VERSION)
        self.assertTrue(any("without a date" in error for error in errors))

    def test_release_state_invalid_date_fails(self) -> None:
        """Final version with an invalid calendar date in the top section fails."""
        content = RELEASE_TOP.replace(
            "## [2.2.0] - 2026-12-28", "## [2.2.0] - 2026-02-30", 1
        )
        errors = check_changelog.changelog_errors(content, FINAL_VERSION)
        self.assertTrue(any("invalid calendar date" in error for error in errors))

    def test_release_state_wrong_top_heading_fails(self) -> None:
        """Final version with a non-version top heading fails."""
        content = RELEASE_TOP.replace(
            "## [2.2.0] - 2026-12-28", "## [Not a version]", 1
        )
        errors = check_changelog.changelog_errors(content, FINAL_VERSION)
        self.assertTrue(any("release state" in error for error in errors))

    def test_invalid_current_version_fails(self) -> None:
        """An invalid current version string fails closed."""
        errors = check_changelog.changelog_errors(VALID, "not-a-version")
        self.assertTrue(any("invalid project version" in error for error in errors))

    def test_no_headings_fails(self) -> None:
        """A changelog without any section headings fails."""
        errors = check_changelog.changelog_errors(
            "# Changelog\n\nNo sections here.\n", DEV_VERSION
        )
        self.assertTrue(any("no section headings" in error for error in errors))

    def test_entry_checks_apply_in_release_state(self) -> None:
        """Entry checks still apply to the newest release section in release state."""
        content = RELEASE_TOP.replace(
            "- Something ([#1](https://example.com/issues/1))",
            "- Something without link",
            1,
        )
        errors = check_changelog.changelog_errors(content, FINAL_VERSION)
        self.assertTrue(
            any(
                "final Markdown ticket or pull request link" in error
                for error in errors
            )
        )

    def test_entry_checks_apply_in_dev_state_release_sections(self) -> None:
        """Entry checks still apply to historical release sections in dev state."""
        content = VALID.replace(
            "- Initial release ([#2](https://example.com/issues/2))",
            "- Initial release without link",
            1,
        )
        errors = check_changelog.changelog_errors(content, DEV_VERSION)
        self.assertTrue(
            any(
                "final Markdown ticket or pull request link" in error
                for error in errors
            )
        )


class ProjectVersionSourceTests(unittest.TestCase):
    """Exercise project_version_source resolution from EG-DOC-41."""

    def resolve(self, tmp: Path) -> str:
        """Resolve the project version from a temporary repository root.

        Args:
            tmp (Path): Temporary repository root.

        Returns:
            str: The resolved project version.
        """
        return check_changelog._resolve_project_version(tmp)

    def test_eg_self_source_passes(self) -> None:
        """EG golden master resolves guidelines_version from .eg.yaml."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            config = (
                "guidelines_version: 2.2.0-dev.0\n"
                "guidelines_repository: https://example.com/eg\n"
                "schema_version: 1\n"
                "project_version_source:\n"
                "  file: .eg.yaml\n"
                "  selector: guidelines_version\n"
                "deviations: []\n"
            )
            (tmp / ".eg.yaml").write_text(config, encoding="utf-8")
            self.assertEqual("2.2.0-dev.0", self.resolve(tmp))

    def test_pyproject_pep621_passes(self) -> None:
        """Python PEP 621 pyproject.toml project.version resolves correctly."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            toml = '[project]\nname = "myapp"\nversion = "0.10.1"\n'
            make_source_repo(tmp, "pyproject.toml", toml, "project.version")
            self.assertEqual("0.10.1", self.resolve(tmp))

    def test_pyproject_poetry_passes(self) -> None:
        """Python Poetry pyproject.toml tool.poetry.version resolves correctly."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            toml = '[tool.poetry]\nname = "myapp"\nversion = "0.10.1"\n'
            make_source_repo(tmp, "pyproject.toml", toml, "tool.poetry.version")
            self.assertEqual("0.10.1", self.resolve(tmp))

    def test_setup_cfg_passes(self) -> None:
        """Python setuptools setup.cfg metadata.version resolves correctly."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            cfg = "[metadata]\nname = myapp\nversion = 0.10.1\n"
            make_source_repo(tmp, "setup.cfg", cfg, "metadata.version")
            self.assertEqual("0.10.1", self.resolve(tmp))

    def test_python_init_version_passes(self) -> None:
        """Python package __version__ marker resolves correctly."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            py = '__version__ = "0.10.1"\n'
            make_source_repo(tmp, "src/my_package/__init__.py", py, "__version__")
            self.assertEqual("0.10.1", self.resolve(tmp))

    def test_maven_pom_passes(self) -> None:
        """Java Maven pom.xml /project/version resolves correctly."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            pom = (
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<project xmlns="http://maven.apache.org/POM/4.0.0">\n'
                "  <modelVersion>4.0.0</modelVersion>\n"
                "  <groupId>com.example</groupId>\n"
                "  <artifactId>myapp</artifactId>\n"
                "  <version>1.4.0</version>\n"
                "</project>\n"
            )
            make_source_repo(tmp, "pom.xml", pom, "/project/version")
            self.assertEqual("1.4.0", self.resolve(tmp))

    def test_gradle_groovy_passes(self) -> None:
        """Java Gradle Groovy build.gradle version assignment resolves correctly."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            gradle = "plugins {\n    id 'java'\n}\n\nversion = '1.4.0'\n"
            make_source_repo(tmp, "build.gradle", gradle, "version")
            self.assertEqual("1.4.0", self.resolve(tmp))

    def test_gradle_kotlin_passes(self) -> None:
        """Java Gradle Kotlin build.gradle.kts version assignment resolves correctly."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            gradle = 'plugins {\n    java\n}\n\nversion = "1.4.0"\n'
            make_source_repo(tmp, "build.gradle.kts", gradle, "version")
            self.assertEqual("1.4.0", self.resolve(tmp))

    def test_gradle_properties_passes(self) -> None:
        """Java Gradle properties gradle.properties version key resolves correctly."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            props = "version=1.4.0\n"
            make_source_repo(tmp, "gradle.properties", props, "version")
            self.assertEqual("1.4.0", self.resolve(tmp))

    def test_nextcloud_info_xml_passes(self) -> None:
        """Nextcloud app appinfo/info.xml /info/version resolves correctly."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            xml = (
                '<?xml version="1.0"?>\n'
                "<info>\n"
                "    <id>myapp</id>\n"
                "    <name>My App</name>\n"
                "    <version>0.1.0-dev</version>\n"
                "</info>\n"
            )
            make_source_repo(tmp, "appinfo/info.xml", xml, "/info/version")
            self.assertEqual("0.1.0-dev", self.resolve(tmp))

    def test_missing_project_version_source_fails(self) -> None:
        """Missing project_version_source in .eg.yaml fails closed."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            make_eg_repo(tmp)
            with self.assertRaises(RuntimeError) as ctx:
                self.resolve(tmp)
            self.assertIn("project_version_source", str(ctx.exception))

    def test_missing_source_file_fails(self) -> None:
        """Declared source file that does not exist fails closed."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            config = (
                "guidelines_version: 2.1.0\n"
                "guidelines_repository: https://example.com/eg\n"
                "schema_version: 1\n"
                "project_version_source:\n"
                "  file: pyproject.toml\n"
                "  selector: project.version\n"
                "deviations: []\n"
            )
            (tmp / ".eg.yaml").write_text(config, encoding="utf-8")
            with self.assertRaises(RuntimeError) as ctx:
                self.resolve(tmp)
            self.assertIn("not found", str(ctx.exception))

    def test_unknown_toml_selector_fails(self) -> None:
        """Unknown TOML selector path fails closed."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            toml = '[project]\nname = "myapp"\nversion = "0.10.1"\n'
            make_source_repo(tmp, "pyproject.toml", toml, "project.unknown")
            with self.assertRaises(RuntimeError) as ctx:
                self.resolve(tmp)
            self.assertIn("not found", str(ctx.exception))

    def test_unsupported_format_fails(self) -> None:
        """Unsupported file format fails closed."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            make_source_repo(tmp, "package.json", '{"version": "1.0.0"}', "version")
            with self.assertRaises(RuntimeError) as ctx:
                self.resolve(tmp)
            self.assertIn("unsupported", str(ctx.exception))

    def test_unresolved_placeholder_fails(self) -> None:
        """Unresolved placeholder value fails closed."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            toml = '[project]\nname = "myapp"\nversion = "${PROJECT_VERSION}"\n'
            make_source_repo(tmp, "pyproject.toml", toml, "project.version")
            with self.assertRaises(RuntimeError) as ctx:
                self.resolve(tmp)
            self.assertIn("static value", str(ctx.exception))

    def test_ambiguous_yaml_key_fails(self) -> None:
        """Ambiguous YAML key (multiple matches) fails closed."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            yaml_content = "version: 1.0.0\nversion: 2.0.0\n"
            make_source_repo(tmp, "config.yaml", yaml_content, "version")
            with self.assertRaises(RuntimeError) as ctx:
                self.resolve(tmp)
            self.assertIn("ambiguous", str(ctx.exception))

    def test_malformed_version_fails(self) -> None:
        """Malformed resolved version fails in changelog_errors."""
        errors = check_changelog.changelog_errors(VALID, "not-a-version")
        self.assertTrue(any("invalid project version" in error for error in errors))

    def test_python_wrong_selector_fails(self) -> None:
        """Python file with non-__version__ selector fails closed."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            py = 'VERSION = "1.0.0"\n'
            make_source_repo(tmp, "src/my_package/__init__.py", py, "VERSION")
            with self.assertRaises(RuntimeError) as ctx:
                self.resolve(tmp)
            self.assertIn("not supported", str(ctx.exception))

    def test_xml_wrong_root_fails(self) -> None:
        """XML selector with wrong root element fails closed."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            xml = "<wrong><version>1.0.0</version></wrong>\n"
            make_source_repo(tmp, "appinfo/info.xml", xml, "/info/version")
            with self.assertRaises(RuntimeError) as ctx:
                self.resolve(tmp)
            self.assertIn("root element", str(ctx.exception))

    def test_cfg_missing_section_fails(self) -> None:
        """CFG selector with missing section fails closed."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            cfg = "[other]\nname = myapp\n"
            make_source_repo(tmp, "setup.cfg", cfg, "metadata.version")
            with self.assertRaises(RuntimeError) as ctx:
                self.resolve(tmp)
            self.assertIn("section", str(ctx.exception))

    def test_no_fallback_to_guidelines_version(self) -> None:
        """Checker never falls back to guidelines_version when source is unresolvable."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            # .eg.yaml has guidelines_version but no project_version_source
            config = (
                "guidelines_version: 2.1.0\n"
                "guidelines_repository: https://example.com/eg\n"
                "schema_version: 1\n"
                "deviations: []\n"
            )
            (tmp / ".eg.yaml").write_text(config, encoding="utf-8")
            with self.assertRaises(RuntimeError) as ctx:
                self.resolve(tmp)
            self.assertIn("project_version_source", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
