# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Verify that CI installs and container images are hard-pinned (EG-COD-21).

Adapted from the EG template's check_pinned_installs.py (MIT): the workflow
install-command and requirements-file pinning checks are unchanged; this
repository adds Docker image digest verification because the template script
does not cover container base images.

Scans every git-tracked workflow file for install commands: `pip install`
package arguments must carry an `==` pin (installing from a requirements file
via `-r` is allowed; the requirements file itself is checked separately), and
`npx --yes <package>` must carry an `@<version>` pin. Every git-tracked
requirements file must pin each requirement with `==`.

Docker image verification covers every git-tracked YAML file. An `image:`
reference is detected in plain mapping form (`image: nginx`), quoted-key form
(`"image": nginx` or `'image': nginx`), and YAML sequence form
(`- image: redis:7`). The scalar value must end with a full 64-lowercase-hex
SHA-256 digest (`@sha256:<64 hex>`) after removing one pair of matching
surrounding quotes; a valid digest prefix followed by trailing junk is
rejected.

Usage:
    python3 .github/workflows/tools/check_pinned_installs.py
"""

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]  # .github/workflows/tools/<file>.py -> repository root
PIP_INSTALL = re.compile(r"\bpip(?:3)?\s+install\s+(?P<args>[^&|]+)")
NPX_INSTALL = re.compile(r"\bnpx\s+--yes\s+(?P<pkg>\S+)")
PINNED_NPX = re.compile(r".+@[0-9A-Za-z][0-9A-Za-z.\-]*$")
# Matches `image:` keys in plain, quoted-key, and YAML sequence form. The
# value capture starts at the first non-whitespace character after the colon
# and extends to end of line (trailing whitespace excluded).
DOCKER_IMAGE = re.compile(r"^\s*(?:-\s+)?[\"']?image[\"']?\s*:\s*(?P<image>\S.*?)\s*$")
# A full 64-lowercase-hex SHA-256 digest anchored at the end of the scalar.
DOCKER_DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")


def check_workflow_text(text: str, name: str) -> list[str]:
    """Return pinning errors for one workflow file's content.

    Args:
        text (str): Workflow file content to scan for install commands.
        name (str): Repository-relative POSIX path of the file, used in findings.

    Returns:
        list[str]: One error per unpinned `pip install` package or `npx --yes` package.
    """
    errors = []
    for line in text.splitlines():
        pip_match = PIP_INSTALL.search(line)
        if pip_match:
            args = pip_match.group("args").split()
            from_file = any(arg.startswith(("-r", "--requirement")) for arg in args)
            packages = [arg for arg in args if not arg.startswith("-")]
            if not from_file:
                for package in packages:
                    if "==" not in package:
                        errors.append(f"{name}: unpinned pip install: {package}")
        npx_match = NPX_INSTALL.search(line)
        if npx_match:
            package = npx_match.group("pkg")
            if not PINNED_NPX.match(package):
                errors.append(f"{name}: unpinned npx install: {package}")
    return errors


def _extract_scalar(raw_value: str) -> str:
    """Extract the YAML scalar value, stripping any trailing comment.

    For quoted scalars (single or double quotes), returns the content inside
    the matching quotes when only whitespace or a comment follows the closing
    quote; a `#` inside quotes is part of the value. Non-comment content
    after a closing quote is suspicious and returns the raw value unchanged
    so the digest check fails. For plain scalars, strips any trailing
    ` # comment` (a hash preceded by whitespace starts a YAML comment outside
    quotes). Docker image names cannot contain whitespace or `#`, so this
    small scanner is sufficient without a full YAML parser.

    Args:
        raw_value (str): Raw value captured after the `image:` colon.

    Returns:
        str: The scalar value without surrounding quotes or trailing comment.
    """
    raw = raw_value.strip()
    if not raw:
        return ""
    if raw[0] in ("'", '"'):
        quote = raw[0]
        i = 1
        while i < len(raw):
            if raw[i] == quote:
                if i + 1 < len(raw) and raw[i + 1] == quote:
                    i += 2
                    continue
                remainder = raw[i + 1 :].strip()
                if not remainder or remainder.startswith("#"):
                    return raw[1:i]
                return raw
            i += 1
        return raw[1:]
    comment_index = raw.find(" #")
    if comment_index >= 0:
        return raw[:comment_index].strip()
    return raw


def check_docker_image_text(text: str, name: str) -> list[str]:
    """Return pinning errors for Docker image references in one YAML file.

    Detects `image:` references in plain mapping form, quoted-key form
    (`"image":` / `'image':`), and YAML sequence form (`- image:`). YAML
    comments outside the scalar are stripped before validation, so a comment
    cannot supply a digest and a real digest followed by an inline comment
    passes. The scalar value must end with a full 64-lowercase-hex SHA-256
    digest after removing one pair of matching surrounding quotes.

    Args:
        text (str): YAML file content to scan for Docker `image:` references.
        name (str): Repository-relative POSIX path of the file, used in findings.

    Returns:
        list[str]: One error per `image:` reference without a trailing
            `@sha256:<64 hex>` digest pin.
    """
    errors = []
    for line in text.splitlines():
        image_match = DOCKER_IMAGE.match(line)
        if image_match:
            image = _extract_scalar(image_match.group("image"))
            if not DOCKER_DIGEST.search(image):
                errors.append(f"{name}: Docker image is not digest-pinned: {image}")
    return errors


def check_requirements_text(text: str, name: str) -> list[str]:
    """Return pinning errors for one requirements file's content.

    Args:
        text (str): Requirements file content to scan line by line.
        name (str): Repository-relative POSIX path of the file, used in findings.

    Returns:
        list[str]: One error per requirement that is not hard-pinned with `==`.
    """
    errors = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "==" not in stripped:
            errors.append(f"{name}: requirement is not hard-pinned with ==: {stripped}")
    return errors


def main() -> int:
    """Check workflow install commands, requirements files, and Docker images for hard pins.

    Returns:
        int: 0 when every install and image is hard-pinned, 1 on findings, 2 on git failure.
    """
    result = subprocess.run(
        ["git", "ls-files", "*.yml", "*.yaml", "*requirements*.txt"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    if result.returncode != 0:
        print(f"ERROR: git failed: {result.stderr.strip()}")
        return 2
    failures = 0
    for name in result.stdout.split():
        text = (REPO_ROOT / name).read_text(encoding="utf-8")
        if name.endswith((".yml", ".yaml")):
            errors = check_workflow_text(text, name) + check_docker_image_text(text, name)
        else:
            errors = check_requirements_text(text, name)
        for error in errors:
            print(f"ERROR: {error}")
            failures += 1
    if failures:
        return 1
    print("All CI installs and Docker images are hard-pinned (EG-COD-21).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
