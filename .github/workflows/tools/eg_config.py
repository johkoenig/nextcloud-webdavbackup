# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
"""Shared .eg.yaml configuration helpers (ADR-0003).

Loads the consumer-local .eg.yaml file, validates it against the JSON Schema
eg.schema.json, and applies the semantic checks: deviation rule IDs must exist
in the pinned rule catalog, open deviations keep CI or review blocked, and
temporary or standing deviations must not be expired or overdue for review. The
pinned version in guidelines_version is authoritative and needs no external
match. Consumer repositories without a local rules/ directory use the committed
eg-rules.json projection; its version must match the .eg.yaml pin. The helper
deviation_applies lets language gates enforce only the approved rule/path scope.
"""

import json
import re
from datetime import date
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any, cast

import jsonschema
import yaml

CONFIG_FILE = ".eg.yaml"
SCHEMA_FILE = "eg.schema.json"
RULE_CATALOG_FILE = "eg-rules.json"
ID_FIELD = re.compile(r"^id:\s*(EG-[A-Z]+-\d+)\s*$", re.M)


class ConfigError(Exception):
    """Raised when .eg.yaml or eg.schema.json cannot be parsed."""


def parse_config(text: str) -> dict[str, Any]:
    """Parse .eg.yaml content into a configuration mapping.

    Args:
        text (str): Raw YAML content of .eg.yaml.

    Returns:
        dict[str, Any]: Parsed configuration mapping.

    Raises:
        ConfigError: When the YAML is invalid or the root is not a mapping.
    """
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ConfigError(f"invalid YAML: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError(f"{CONFIG_FILE} root must be a mapping")
    return cast(dict[str, Any], data)


def load_schema(root: Path) -> dict[str, Any]:
    """Load the JSON Schema eg.schema.json from the repository root.

    Args:
        root (Path): Repository root directory containing eg.schema.json.

    Returns:
        dict[str, Any]: Parsed JSON Schema.

    Raises:
        ConfigError: When the schema file is missing or invalid JSON.
    """
    try:
        return cast(dict[str, Any], json.loads((root / SCHEMA_FILE).read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigError(f"cannot load {SCHEMA_FILE}: {error}") from error


def schema_errors(config: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    """Return JSON Schema validation errors for a configuration.

    Args:
        config (dict[str, Any]): Parsed .eg.yaml configuration.
        schema (dict[str, Any]): JSON Schema to validate against.

    Returns:
        list[str]: One error per schema violation, empty when the configuration is valid.
    """
    validator = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
    errors = []
    for error in sorted(validator.iter_errors(config), key=lambda item: list(item.absolute_path)):
        location = "/".join(str(part) for part in error.absolute_path) or "<root>"
        errors.append(f"{location}: {error.message}")
    return errors


def local_rule_ids(root: Path) -> set[str]:
    """Collect rule IDs from a local rules/EG-*.md catalog when present.

    Args:
        root (Path): Repository root directory possibly containing rules/.

    Returns:
        set[str]: Rule IDs found in the local rule catalog, empty when absent.
    """
    ids = set()
    for path in sorted((root / "rules").glob("EG-*.md")):
        match = ID_FIELD.search(path.read_text(encoding="utf-8"))
        if match:
            ids.add(match.group(1))
    return ids


def load_rule_catalog(root: Path) -> tuple[set[str], str | None]:
    """Load rule IDs locally or from the committed consumer projection.

    Args:
        root (Path): Repository root containing rules/ or eg-rules.json.

    Returns:
        tuple[set[str], str | None]: Rule IDs and the projection version; the
        version is None for a local rules/ catalog.

    Raises:
        ConfigError: When eg-rules.json is missing required fields or invalid.
    """
    local_ids = local_rule_ids(root)
    if local_ids:
        return local_ids, None
    catalog_path = root / RULE_CATALOG_FILE
    if not catalog_path.is_file():
        return set(), None
    try:
        data = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigError(f"cannot load {RULE_CATALOG_FILE}: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError(f"{RULE_CATALOG_FILE} root must be an object")
    version = data.get("guidelines_version")
    rules = data.get("rules")
    if not isinstance(version, str) or not version:
        raise ConfigError(f"{RULE_CATALOG_FILE} needs a guidelines_version string")
    if not isinstance(rules, list) or any(not isinstance(rule, str) for rule in rules):
        raise ConfigError(f"{RULE_CATALOG_FILE} needs a rules string array")
    return set(rules), version


def known_rule_ids(root: Path) -> set[str]:
    """Collect valid rule IDs from the local or committed pinned catalog.

    Args:
        root (Path): Repository root directory containing the catalog.

    Returns:
        set[str]: Rule IDs available for ADR-0003 deviation validation.
    """
    return load_rule_catalog(root)[0]


def _parse_date(value: Any) -> date | None:
    """Parse a quoted ISO calendar date, returning None when invalid.

    Args:
        value (Any): Value of approved_at or review_by; YAML date values and
            non-string values are rejected because the schema requires strings.

    Returns:
        date | None: Parsed date, or None when the value is not an ISO date string.
    """
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def semantic_errors(config: dict[str, Any], known_rules: set[str], today: date) -> list[str]:
    """Return semantic validation errors beyond the JSON Schema (ADR-0003).

    Args:
        config (dict[str, Any]): Parsed .eg.yaml configuration.
        known_rules (set[str]): Rule IDs present in the rule catalog.
        today (date): Current date used for expiry and review checks.

    Returns:
        list[str]: One error per semantic violation, empty when valid.
    """
    errors: list[str] = []
    deviations = config.get("deviations")
    if not isinstance(deviations, list):
        return errors
    for index, deviation in enumerate(deviations):
        label = f"deviations[{index}]"
        if not isinstance(deviation, dict):
            errors.append(f"{label}: must be a mapping")
            continue
        rule = deviation.get("rule")
        if not isinstance(rule, str) or rule not in known_rules:
            errors.append(f"{label}: unknown rule ID {rule!r}")
        status = deviation.get("status")
        if status == "open":
            errors.append(f"{label}: status 'open' is not approved and keeps CI or review blocked (ADR-0003)")
        approved = _parse_date(deviation.get("approved_at"))
        review = _parse_date(deviation.get("review_by"))
        if approved is None:
            errors.append(f"{label}: approved_at must be a quoted ISO date (YYYY-MM-DD)")
        if review is None:
            errors.append(f"{label}: review_by must be a quoted ISO date (YYYY-MM-DD)")
        if approved is not None and review is not None:
            if review < approved:
                errors.append(f"{label}: review_by {review} is before approved_at {approved}")
            elif status in {"temporary", "standing"} and review < today:
                state = "expired" if status == "temporary" else "overdue for review"
                errors.append(f"{label}: {status} deviation {state} (review_by {review} before {today})")
    return errors


def deviation_applies(config: dict[str, Any], rule: str, path: str, today: date) -> bool:
    """Return whether an active deviation covers one rule and repository path.

    Args:
        config (dict[str, Any]): Parsed .eg.yaml configuration.
        rule (str): Fully qualified rule ID such as EG-COD-31.
        path (str): Repository-relative path using either slash direction.
        today (date): Current date used for expiry and review checks.

    Returns:
        bool: True when a temporary or standing deviation is active and its
        optional path globs cover the normalized repository-relative path.
    """
    normalized_path = path.replace("\\", "/").lstrip("/")
    while normalized_path.startswith("./"):
        normalized_path = normalized_path[2:]
    deviations = config.get("deviations")
    if not isinstance(deviations, list):
        return False
    for deviation in deviations:
        if not isinstance(deviation, dict) or deviation.get("rule") != rule:
            continue
        if deviation.get("status") not in {"temporary", "standing"}:
            continue
        review = _parse_date(deviation.get("review_by"))
        if review is None or review < today:
            continue
        patterns = deviation.get("paths")
        if not isinstance(patterns, list) or not patterns:
            return True
        if any(isinstance(pattern, str) and fnmatchcase(normalized_path, pattern) for pattern in patterns):
            return True
    return False


def config_errors(root: Path, today: date) -> list[str]:
    """Validate the repository's .eg.yaml and return all errors.

    A missing .eg.yaml is not an error: repositories without deviations are not
    forced to adopt the file. A committed eg-rules.json projection must carry
    the same guidelines_version as .eg.yaml and is required when deviations are
    present without a local rules/ catalog.

    Args:
        root (Path): Repository root directory.
        today (date): Current date used for expiry and review checks.

    Returns:
        list[str]: One error per violation, empty when the configuration is valid or absent.
    """
    config_path = root / CONFIG_FILE
    if not config_path.is_file():
        return []
    config = parse_config(config_path.read_text(encoding="utf-8"))
    errors = schema_errors(config, load_schema(root))
    known_rules, catalog_version = load_rule_catalog(root)
    configured_version = config.get("guidelines_version")
    if catalog_version is not None and isinstance(configured_version, str):
        if catalog_version.removeprefix("v") != configured_version.removeprefix("v"):
            errors.append(
                f"{RULE_CATALOG_FILE}: guidelines_version {catalog_version!r} does not match "
                f"{CONFIG_FILE} pin {configured_version!r}"
            )
    deviations = config.get("deviations")
    if not known_rules and isinstance(deviations, list) and deviations:
        errors.append(f"{RULE_CATALOG_FILE}: pinned rule catalog is required to validate deviations")
    errors.extend(semantic_errors(config, known_rules, today))
    return errors
