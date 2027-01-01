# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Resolve the consumer project version from its explicit source mapping.

The `.eg.yaml` `project_version_source` mapping declares one static `file` and
`selector`. The EG `guidelines_version` pin is never used as a fallback. The
same resolver serves changelog, version-history, and release checks, including
reads at exact Git revisions.
"""

import configparser
import re
import subprocess
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

CONFIG_FILE = ".eg.yaml"
PROJECT_VERSION_SOURCE = re.compile(
    r"project_version_source:\s*\n\s+file:\s*['\"]?([^'\"\n]+)['\"]?\s*\n\s+selector:\s*['\"]?([^'\"\n]+)['\"]?",
    re.MULTILINE,
)
YAML_KEY = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*['\"]?([^'\"\n]+)['\"]?\s*$", re.MULTILINE
)
PY_VERSION = re.compile(r"^__version__\s*=\s*['\"]([^'\"]+)['\"]", re.MULTILINE)
GRADLE_VERSION = re.compile(r"^version\s*=\s*['\"]([^'\"]+)['\"]", re.MULTILINE)
PROPERTIES_VERSION = re.compile(r"^version\s*=\s*([^\s#]+)", re.MULTILINE)


def _resolve_yaml_key(text: str, key: str) -> str:
    """Resolve a simple YAML key value.

    Args:
        text (str): YAML file content.
        key (str): Top-level key name.

    Returns:
        str: The resolved value.

    Raises:
        RuntimeError: When the key is missing, ambiguous, or has a non-scalar value.
    """
    pattern = re.compile(
        rf"^{re.escape(key)}:\s*['\"]?([^'\"\n]+)['\"]?\s*$", re.MULTILINE
    )
    matches = [m.group(1) for m in pattern.finditer(text)]
    if not matches:
        raise RuntimeError(f"selector {key!r} not found in YAML file")
    if len(matches) > 1:
        raise RuntimeError(
            f"selector {key!r} is ambiguous in YAML file: {len(matches)} matches"
        )
    value: str = matches[0].strip()
    if not value or value.startswith(("$", "{", "[")):
        raise RuntimeError(f"selector {key!r} does not resolve to a static value")
    return value


def _resolve_toml_path(text: str, path: str) -> str:
    """Resolve a dotted TOML path.

    Args:
        text (str): TOML file content.
        path (str): Dotted path such as 'project.version' or 'tool.poetry.version'.

    Returns:
        str: The resolved version string.

    Raises:
        RuntimeError: When the path is missing, the TOML is invalid, or the value is not a string.
    """
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise RuntimeError(f"invalid TOML: {error}") from error
    current: object = data
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            raise RuntimeError(f"selector {path!r} not found in TOML file")
        current = current[part]
    if not isinstance(current, str):
        raise RuntimeError(f"selector {path!r} does not resolve to a string value")
    if not current or current.startswith(("$", "{", "[")):
        raise RuntimeError(f"selector {path!r} does not resolve to a static value")
    return current


def _resolve_cfg_key(text: str, selector: str) -> str:
    """Resolve a configparser section.key selector.

    Args:
        text (str): CFG file content.
        selector (str): Section.key such as 'metadata.version'.

    Returns:
        str: The resolved value.

    Raises:
        RuntimeError: When the selector is malformed, the section or key is missing.
    """
    if "." not in selector:
        raise RuntimeError(
            f"CFG selector {selector!r} must be of the form 'section.key'"
        )
    section, key = selector.split(".", 1)
    parser = configparser.ConfigParser()
    try:
        parser.read_string(text)
    except configparser.Error as error:
        raise RuntimeError(f"invalid CFG: {error}") from error
    if not parser.has_section(section):
        raise RuntimeError(f"selector {selector!r}: section {section!r} not found")
    if not parser.has_option(section, key):
        raise RuntimeError(
            f"selector {selector!r}: key {key!r} not found in section {section!r}"
        )
    value = parser.get(section, key).strip()
    if not value or value.startswith(("$", "{", "[")):
        raise RuntimeError(f"selector {selector!r} does not resolve to a static value")
    return value


def _resolve_python_version(text: str, selector: str) -> str:
    """Resolve a Python __version__ assignment.

    Args:
        text (str): Python source content.
        selector (str): Variable name, expected to be '__version__'.

    Returns:
        str: The resolved version string.

    Raises:
        RuntimeError: When the selector is not '__version__' or the assignment is missing.
    """
    if selector != "__version__":
        raise RuntimeError(
            f"Python selector {selector!r} is not supported; expected '__version__'"
        )
    match = PY_VERSION.search(text)
    if match is None:
        raise RuntimeError("selector '__version__' not found in Python file")
    return match.group(1).strip()


def _strip_namespace(tag: str) -> str:
    """Strip an XML namespace from an element tag.

    Args:
        tag (str): Element tag possibly containing a namespace like '{ns}tag'.

    Returns:
        str: The local tag name without the namespace.
    """
    if tag.startswith("{"):
        return tag.split("}", 1)[1]
    return tag


def _resolve_xml_path(text: str, selector: str) -> str:
    """Resolve an XML element path.

    Args:
        text (str): XML file content.
        selector (str): Element path such as '/project/version' or '/info/version'.

    Returns:
        str: The resolved text content of the element.

    Raises:
        RuntimeError: When the XML is invalid, the path is malformed, or the element is missing.
    """
    if not selector.startswith("/"):
        raise RuntimeError(f"XML selector {selector!r} must start with '/'")
    parts = [p for p in selector.split("/") if p]
    if not parts:
        raise RuntimeError(f"XML selector {selector!r} is empty")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise RuntimeError(f"invalid XML: {error}") from error
    # Walk from the root, stripping namespaces for comparison.
    if _strip_namespace(root.tag) != parts[0]:
        raise RuntimeError(
            f"selector {selector!r}: root element is {_strip_namespace(root.tag)!r}, expected {parts[0]!r}"
        )
    current = root
    for part in parts[1:]:
        found = None
        for child in current:
            if _strip_namespace(child.tag) == part:
                found = child
                break
        if found is None:
            raise RuntimeError(f"selector {selector!r}: element {part!r} not found")
        current = found
    value = (current.text or "").strip()
    if not value:
        raise RuntimeError(f"selector {selector!r} resolves to an empty value")
    return value


def _resolve_gradle_version(text: str, selector: str) -> str:
    """Resolve a static Gradle version assignment.

    Args:
        text (str): Gradle script content (Groovy or Kotlin DSL).
        selector (str): Expected to be 'version'.

    Returns:
        str: The resolved version string.

    Raises:
        RuntimeError: When the selector is not 'version' or no static assignment exists.
    """
    if selector != "version":
        raise RuntimeError(
            f"Gradle selector {selector!r} is not supported; expected 'version'"
        )
    match = GRADLE_VERSION.search(text)
    if match is None:
        raise RuntimeError(
            "selector 'version' not found as a static assignment in Gradle file"
        )
    return match.group(1).strip()


def _resolve_properties_version(text: str, selector: str) -> str:
    """Resolve a Java properties version key.

    Args:
        text (str): Properties file content.
        selector (str): Expected to be 'version'.

    Returns:
        str: The resolved version string.

    Raises:
        RuntimeError: When the selector is not 'version' or the key is missing.
    """
    if selector != "version":
        raise RuntimeError(
            f"Properties selector {selector!r} is not supported; expected 'version'"
        )
    match = PROPERTIES_VERSION.search(text)
    if match is None:
        raise RuntimeError("selector 'version' not found in properties file")
    return match.group(1).strip()


def _read_text(root: Path, relative: str, rev: str | None) -> str:
    """Read one UTF-8 source file from the working tree or a Git revision.

    Args:
        root (Path): Repository root directory.
        relative (str): Repository-relative POSIX file path.
        rev (str | None): Git revision, or None for the working tree.

    Returns:
        str: Decoded file content.

    Raises:
        RuntimeError: When the file cannot be read at the requested revision.
    """
    if rev is None:
        try:
            return (root / relative).read_text(encoding="utf-8")
        except OSError as error:
            raise RuntimeError(f"cannot read {relative}: {error}") from error
    result = subprocess.run(
        ["git", "show", f"{rev}:{relative}"], capture_output=True, text=True, cwd=root
    )
    if result.returncode != 0:
        raise RuntimeError(f"cannot read {relative} at {rev}: {result.stderr.strip()}")
    return result.stdout


def project_version_source(config_text: str) -> tuple[str, str]:
    """Return the declared source file and selector from `.eg.yaml` content.

    Args:
        config_text (str): Raw `.eg.yaml` content.

    Returns:
        tuple[str, str]: Repository-relative source file and format-native selector.

    Raises:
        RuntimeError: When the mapping is missing.
    """
    source_match = PROJECT_VERSION_SOURCE.search(config_text)
    if source_match is None:
        raise RuntimeError(
            f"{CONFIG_FILE} must contain a 'project_version_source' mapping with 'file' and 'selector' (EG-DOC-41)"
        )
    return source_match.group(1).strip(), source_match.group(2).strip()


def resolve_project_version_text(config_text: str, file_text: str) -> str:
    """Resolve a project version from mapping and declared source content.

    Args:
        config_text (str): Raw `.eg.yaml` content containing the mapping.
        file_text (str): Content of the declared project-version source file.

    Returns:
        str: Static project version resolved with the declared selector.

    Raises:
        RuntimeError: When the mapping, format, selector, or value is invalid.
    """
    source_file, selector = project_version_source(config_text)
    suffix = Path(source_file).suffix.lower()
    name = Path(source_file).name.lower()
    if suffix in {".yaml", ".yml"} or name == ".eg.yaml":
        return _resolve_yaml_key(file_text, selector)
    if suffix == ".toml":
        return _resolve_toml_path(file_text, selector)
    if suffix == ".cfg":
        return _resolve_cfg_key(file_text, selector)
    if suffix == ".py":
        return _resolve_python_version(file_text, selector)
    if suffix == ".xml":
        return _resolve_xml_path(file_text, selector)
    if name in {"build.gradle", "build.gradle.kts"}:
        return _resolve_gradle_version(file_text, selector)
    if name == "gradle.properties":
        return _resolve_properties_version(file_text, selector)
    raise RuntimeError(
        f"unsupported version source format for file {source_file!r} (EG-DOC-41)"
    )


def resolve_project_version(
    root: Path, rev: str | None = None, *, config_rev: str | None = None
) -> str:
    """Resolve the project version from the declared source at one revision.

    Args:
        root (Path): Repository root directory.
        rev (str | None): Git revision, or None for the working tree.
        config_rev (str | None): Revision supplying the mapping; defaults to `rev`.

    Returns:
        str: Static project version declared by `project_version_source`.

    Raises:
        RuntimeError: When the mapping, file, selector, or value is invalid.
    """
    config_text = _read_text(
        root, CONFIG_FILE, rev if config_rev is None else config_rev
    )
    source_file, _ = project_version_source(config_text)
    if rev is None and not (root / source_file).is_file():
        raise RuntimeError(f"declared version source file {source_file!r} not found")
    file_text = _read_text(root, source_file, rev)
    return resolve_project_version_text(config_text, file_text)
