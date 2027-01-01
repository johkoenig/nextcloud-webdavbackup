# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

"""Optional tests for project-version and release-tag validation."""

import unittest
from pathlib import Path

import support  # noqa: F401
import check_project_version as versions


class ProjectVersionTests(unittest.TestCase):
    """Version syntax and tag identity are validated independently."""

    def test_accepts_supported_project_versions(self) -> None:
        """Final, development, and PEP 440 development versions pass."""
        for candidate in ("1.2.3", "2.0.0-dev.0", "2.0.0.dev0"):
            with self.subTest(candidate=candidate):
                self.assertEqual([], versions.version_errors(candidate))

    def test_rejects_invalid_project_versions(self) -> None:
        """Incomplete, zero-padded, and epoch versions are rejected."""
        for candidate in ("1.2", "01.2.3", "1!2.0.0"):
            with self.subTest(candidate=candidate):
                self.assertTrue(versions.version_errors(candidate))

    def test_rejects_non_final_tag(self) -> None:
        """A release candidate tag is not final-release eligible."""
        self.assertTrue(versions.tag_errors("v1.2.3-rc.1", "1.2.3"))

    def test_accepts_permanent_immutable_alpha_tag(self) -> None:
        """Only the immutable legacy alpha tag is exempt from final-tag form."""
        self.assertEqual(
            [], versions.tag_errors("v0.1.0-alpha.1", "0.1.0-alpha.1")
        )

    def test_permanent_alpha_tag_still_requires_version_identity(self) -> None:
        """The legacy exception never hides a tag/version mismatch."""
        self.assertTrue(versions.tag_errors("v0.1.0-alpha.1", "0.1.0"))

    def test_other_alpha_tags_remain_rejected(self) -> None:
        """The exception does not extend to any other prerelease tag."""
        self.assertTrue(versions.tag_errors("v0.1.0-alpha.2", "0.1.0-alpha.2"))

    def test_permanent_exception_has_adjacent_owner_documentation(self) -> None:
        """The owner decision stays directly above the exception constant."""
        script = Path(__file__).resolve().parents[2] / ".github/workflows/tools/check_project_version.py"
        lines = script.read_text(encoding="utf-8").splitlines()
        constant = 'PERMANENT_NON_FINAL_TAGS = frozenset({"v0.1.0-alpha.1"})'
        index = lines.index(constant)
        self.assertEqual(
            [
                "# Owner decision (2027-01-01): retain the immutable historical tag",
                "# v0.1.0-alpha.1 permanently as a legacy exception; no .eg.yaml deviation.",
                "# Every other non-final tag remains invalid; tag/version identity is enforced.",
            ],
            lines[index - 3 : index],
        )

    def test_rejects_final_tag_version_mismatch(self) -> None:
        """A final tag must identify the same project version."""
        self.assertTrue(versions.tag_errors("v1.2.4", "1.2.3"))

    def test_accepts_matching_final_tag_and_version(self) -> None:
        """A matching final tag and project version pass."""
        self.assertEqual([], versions.tag_errors("v1.2.3", "1.2.3"))


if __name__ == "__main__":
    unittest.main()
