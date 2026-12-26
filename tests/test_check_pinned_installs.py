# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Tests for .github/workflows/tools/check_pinned_installs.py (EG-COD-21).

Adapted from the EG template's test_check_pinned_installs.py (MIT): the
workflow and requirements test cases are unchanged; this repository adds
Docker image digest test cases for the adapted check_docker_image_text,
including negative controls for quoted-key form, YAML sequence form, and
digest-plus-trailing-junk bypasses.
"""

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import check_pinned_installs as pins

DIGEST = "36d602920e7bea51b323869acfd1ea0293d9813b15496eab8ccbcb5ff21ae441"


class WorkflowTextTests(unittest.TestCase):
    """Workflow install commands must be hard-pinned."""

    def test_pinned_pip_install_passes(self) -> None:
        text = "        run: pip install mdformat==1.0.0 coverage==7.18.0\n"
        self.assertEqual([], pins.check_workflow_text(text, "eg.yml"))

    def test_unpinned_pip_install_fails(self) -> None:
        text = "        run: pip install mdformat mdformat-gfm\n"
        errors = pins.check_workflow_text(text, "eg.yml")
        self.assertEqual(2, len(errors))
        self.assertTrue(all("unpinned pip install" in error for error in errors))

    def test_requirements_file_install_passes(self) -> None:
        text = "        run: pip install -r requirements-ci.txt\n"
        self.assertEqual([], pins.check_workflow_text(text, "eg.yml"))

    def test_pip3_and_module_forms_caught(self) -> None:
        text = "        run: pip3 install coverage\n        run: python3 -m pip install mdformat\n"
        errors = pins.check_workflow_text(text, "eg.yml")
        self.assertEqual(2, len(errors))

    def test_pinned_npx_passes(self) -> None:
        text = '        run: npx --yes markdownlint-cli2@0.25.0 --config .markdownlint.yaml "**/*.md"\n'
        self.assertEqual([], pins.check_workflow_text(text, "eg.yml"))

    def test_scoped_pinned_npx_passes(self) -> None:
        text = "        run: npx --yes @commitlint/cli@19.8.1 --from abc --to HEAD\n"
        self.assertEqual([], pins.check_workflow_text(text, "eg.yml"))

    def test_unpinned_npx_fails(self) -> None:
        text = '        run: npx --yes markdownlint-cli2 --config .markdownlint.yaml "**/*.md"\n'
        errors = pins.check_workflow_text(text, "eg.yml")
        self.assertTrue(any("unpinned npx install" in error for error in errors))

    def test_non_install_lines_ignored(self) -> None:
        text = "        run: python3 .github/workflows/tools/check_changelog.py\n      - uses: actions/checkout@abc123 # v7\n"
        self.assertEqual([], pins.check_workflow_text(text, "eg.yml"))


class DockerImageTextTests(unittest.TestCase):
    """Docker image references must be digest-pinned (repo adaptation)."""

    def test_digest_pinned_image_passes(self) -> None:
        text = f"    image: nextcloud:34-apache@sha256:{DIGEST}\n"
        self.assertEqual([], pins.check_docker_image_text(text, "docker-compose.yml"))

    def test_quoted_value_digest_pinned_passes(self) -> None:
        text = f'    image: "nextcloud:34-apache@sha256:{DIGEST}"\n'
        self.assertEqual([], pins.check_docker_image_text(text, "docker-compose.yml"))

    def test_single_quoted_value_digest_pinned_passes(self) -> None:
        text = f"    image: 'nextcloud:34-apache@sha256:{DIGEST}'\n"
        self.assertEqual([], pins.check_docker_image_text(text, "docker-compose.yml"))

    def test_tag_only_image_fails(self) -> None:
        text = "    image: nextcloud:34-apache\n"
        errors = pins.check_docker_image_text(text, "docker-compose.yml")
        self.assertEqual(1, len(errors))
        self.assertIn("not digest-pinned", errors[0])

    def test_latest_tag_fails(self) -> None:
        text = "    image: nextcloud:latest\n"
        errors = pins.check_docker_image_text(text, "docker-compose.yml")
        self.assertEqual(1, len(errors))

    def test_short_digest_fails(self) -> None:
        text = "    image: nextcloud:34-apache@sha256:abc123\n"
        errors = pins.check_docker_image_text(text, "docker-compose.yml")
        self.assertEqual(1, len(errors))

    def test_double_quoted_key_unpinned_fails(self) -> None:
        """Regression: `"image": nginx` bypassed the plain-key regex."""
        text = '    "image": nginx\n'
        errors = pins.check_docker_image_text(text, "docker-compose.yml")
        self.assertEqual(1, len(errors))
        self.assertIn("not digest-pinned", errors[0])

    def test_single_quoted_key_unpinned_fails(self) -> None:
        """Regression: `'image': nginx` bypassed the plain-key regex."""
        text = "    'image': nginx\n"
        errors = pins.check_docker_image_text(text, "docker-compose.yml")
        self.assertEqual(1, len(errors))
        self.assertIn("not digest-pinned", errors[0])

    def test_double_quoted_key_pinned_passes(self) -> None:
        text = f'    "image": "nginx@sha256:{DIGEST}"\n'
        self.assertEqual([], pins.check_docker_image_text(text, "docker-compose.yml"))

    def test_sequence_form_unpinned_fails(self) -> None:
        """Regression: `- image: redis:7` bypassed the plain-mapping regex."""
        text = "    - image: redis:7\n"
        errors = pins.check_docker_image_text(text, "docker-compose.yml")
        self.assertEqual(1, len(errors))
        self.assertIn("not digest-pinned", errors[0])

    def test_sequence_form_pinned_passes(self) -> None:
        text = f"    - image: redis:7@sha256:{DIGEST}\n"
        self.assertEqual([], pins.check_docker_image_text(text, "docker-compose.yml"))

    def test_digest_plus_trailing_junk_fails(self) -> None:
        """Regression: a valid digest prefix followed by junk was accepted."""
        text = f"    image: nginx@sha256:{DIGEST}junk\n"
        errors = pins.check_docker_image_text(text, "docker-compose.yml")
        self.assertEqual(1, len(errors))
        self.assertIn("not digest-pinned", errors[0])

    def test_digest_plus_trailing_space_junk_fails(self) -> None:
        text = f"    image: nginx@sha256:{DIGEST} extra\n"
        errors = pins.check_docker_image_text(text, "docker-compose.yml")
        self.assertEqual(1, len(errors))

    def test_digest_inside_quotes_plus_trailing_junk_fails(self) -> None:
        text = f'    image: "nginx@sha256:{DIGEST}"junk\n'
        errors = pins.check_docker_image_text(text, "docker-compose.yml")
        self.assertEqual(1, len(errors))

    def test_comment_cannot_supply_digest(self) -> None:
        """Regression: `image: nginx # @sha256:<64hex>` passed via comment."""
        text = f"    image: nginx # @sha256:{DIGEST}\n"
        errors = pins.check_docker_image_text(text, "docker-compose.yml")
        self.assertEqual(1, len(errors))
        self.assertIn("not digest-pinned", errors[0])

    def test_real_digest_plus_comment_passes(self) -> None:
        """Regression: a real digest followed by ` # pinned` was rejected."""
        text = f"    image: nginx@sha256:{DIGEST} # pinned\n"
        self.assertEqual([], pins.check_docker_image_text(text, "docker-compose.yml"))

    def test_quoted_scalar_with_hash_inside_passes(self) -> None:
        """A `#` inside a quoted scalar is part of the value, not a comment."""
        text = f'    image: "nginx@sha256:{DIGEST}" # comment after quote\n'
        self.assertEqual([], pins.check_docker_image_text(text, "docker-compose.yml"))

    def test_quoted_scalar_comment_cannot_supply_digest(self) -> None:
        text = f'    image: "nginx" # @sha256:{DIGEST}\n'
        errors = pins.check_docker_image_text(text, "docker-compose.yml")
        self.assertEqual(1, len(errors))

    def test_uppercase_digest_fails(self) -> None:
        text = f"    image: nginx@sha256:{DIGEST.upper()}\n"
        errors = pins.check_docker_image_text(text, "docker-compose.yml")
        self.assertEqual(1, len(errors))

    def test_comment_lines_ignored(self) -> None:
        text = "# image: not-a-real-image\n  # image: also-not-real\n"
        self.assertEqual([], pins.check_docker_image_text(text, "docker-compose.yml"))

    def test_non_image_lines_ignored(self) -> None:
        text = "services:\n  nextcloud:\n    restart: unless-stopped\n    ports:\n      - \"8080:80\"\n"
        self.assertEqual([], pins.check_docker_image_text(text, "docker-compose.yml"))

    def test_similar_key_names_ignored(self) -> None:
        text = "    my_image: nginx\n    image_pull_policy: Always\n    someimage: value\n"
        self.assertEqual([], pins.check_docker_image_text(text, "docker-compose.yml"))

    def test_multiple_images_all_checked(self) -> None:
        text = (
            f"    image: nextcloud:34-apache@sha256:{DIGEST}\n"
            "    image: mariadb:11\n"
            f"    image: redis:7-alpine@sha256:{DIGEST}\n"
        )
        errors = pins.check_docker_image_text(text, "docker-compose.yml")
        self.assertEqual(1, len(errors))
        self.assertIn("mariadb:11", errors[0])


class RequirementsTextTests(unittest.TestCase):
    """Requirements files must pin every dependency with ==."""

    def test_pinned_requirements_pass(self) -> None:
        text = "# comment\n\nmdformat==1.0.0\ncoverage==7.18.0\n"
        self.assertEqual([], pins.check_requirements_text(text, "requirements-ci.txt"))

    def test_unpinned_requirement_fails(self) -> None:
        text = "mdformat==1.0.0\ncoverage\n"
        errors = pins.check_requirements_text(text, "requirements-ci.txt")
        self.assertTrue(any("not hard-pinned" in error for error in errors))

    def test_range_requirement_fails(self) -> None:
        text = "mdformat>=0.7\n"
        errors = pins.check_requirements_text(text, "requirements-ci.txt")
        self.assertTrue(errors)


class MainTests(unittest.TestCase):
    """The CLI scans git-tracked workflows and requirements files."""

    def test_git_failure_returns_2(self) -> None:
        with patch("subprocess.run") as run:
            run.return_value.returncode = 1
            run.return_value.stderr = "boom"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(2, pins.main())

    def test_clean_tree_passes(self) -> None:
        with patch("subprocess.run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = ""
            with redirect_stdout(io.StringIO()):
                self.assertEqual(0, pins.main())


class RepositoryTests(unittest.TestCase):
    """The real repository passes its own pinning check (EG-COD-21)."""

    def test_repository_installs_are_pinned(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            code = pins.main()
        self.assertEqual(code, 0, output.getvalue())


if __name__ == "__main__":
    unittest.main()
