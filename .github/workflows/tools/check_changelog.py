# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

"""Changelog structure and entry check (EG-DOC-41, Keep a Changelog).

Verifies that CHANGELOG.md follows Keep a Changelog and the EG-DOC-41
top-section contract. The current project version is resolved from the
explicitly declared `project_version_source` mapping in `.eg.yaml`
(`file` + `selector`). The EG pin `guidelines_version` is authoritative for
EG-internal markers only and is never used implicitly as a consumer project
version.

The required state is determined by the resolved project version:

- Dev state (prerelease or PEP 440 non-final version, e.g. `2.2.0-dev.0` or
  `2.2.0.dev0`): the top section must be `## [Unreleased]` with all six
  categories (Added, Changed, Deprecated, Removed, Fixed, Security). No
  `Unreleased` section may appear below the top.
- Release state (suffix-less final `X.Y.Z` version, e.g. `2.2.0`): the top
  section must be `## [X.Y.Z] - YYYY-MM-DD` matching the project version
  exactly, with a valid calendar date. No `Unreleased` section may appear
  anywhere.
- Every other combination fails closed with an actionable error.

Release sections are newest first under version-tag headings. Every entry in
Unreleased and every release section must occupy one physical Markdown source
line, contain at most 140 visible-source Unicode code points, and end with a
Markdown link to its ticket or pull request. No release history is exempt.

Usage:
    python3 .github/workflows/tools/check_changelog.py
"""

import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import project_version

CHANGELOG = "CHANGELOG.md"
CONFIG_FILE = project_version.CONFIG_FILE
CATEGORIES = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")
VERSION_HEADING = re.compile(r"^## \[(\d+)\.(\d+)\.(\d+)\]", re.MULTILINE)
SECTION_HEADING = re.compile(r"^## \[([^\]]+)\]")
FULL_HEADING = re.compile(
    r"^## \[([^\]]+)\](?:\s+-\s+(\d{4}-\d{2}-\d{2}))?\s*$", re.MULTILINE
)
RELEASE_NAME = re.compile(r"^\d+\.\d+\.\d+(?:[-+].*)?$")
VERSION_STRING = re.compile(
    r"^(\d+)\.(\d+)\.(\d+)(?:[-+.]([0-9A-Za-z][0-9A-Za-z.-]*))?$"
)
PROJECT_VERSION_SOURCE = project_version.PROJECT_VERSION_SOURCE
YAML_KEY = project_version.YAML_KEY
PY_VERSION = project_version.PY_VERSION
GRADLE_VERSION = project_version.GRADLE_VERSION
PROPERTIES_VERSION = project_version.PROPERTIES_VERSION
BACKTICK_RUN = re.compile(r"`+")
TICKET_OR_PR_DESTINATION = re.compile(
    r"(?:^|/)(?:issues|tickets|pull|pulls)/\d+(?=[/?#\s]|$)"
)
MAX_VISIBLE_CODE_POINTS = 140

CodeSpan = tuple[int, int, int, int]


@dataclass(frozen=True)
class MarkdownLink:
    """Source locations and values of one inline Markdown link.

    Attributes:
        start (int): Zero-based position of the label's opening square bracket.
        end (int): Exclusive position after the destination's closing parenthesis.
        label (str): Link label without its outer square brackets.
        destination (str): Link destination without surrounding parentheses.
        destination_start (int): Zero-based start of the destination.
        destination_end (int): Exclusive end of the destination.
    """

    start: int
    end: int
    label: str
    destination: str
    destination_start: int
    destination_end: int


def _code_span_end(text: str, start: int) -> int | None:
    """Find the end of a backtick code span.

    Args:
        text (str): Markdown source to scan.
        start (int): Zero-based position of an opening backtick run.

    Returns:
        int | None: Exclusive end of the code span, or None when it is unclosed.
    """
    opening = BACKTICK_RUN.match(text, start)
    if opening is None:
        return None
    delimiter = opening.group(0)
    search_from = opening.end()
    while True:
        closing = text.find(delimiter, search_from)
        if closing < 0:
            return None
        closing_run = BACKTICK_RUN.match(text, closing)
        if closing_run is not None and closing_run.group(0) == delimiter:
            return closing_run.end()
        search_from = closing_run.end() if closing_run is not None else closing + 1


def _matching_delimiter(text: str, start: int, opening: str, closing: str) -> int:
    """Find a balanced Markdown delimiter outside code spans and escapes.

    Args:
        text (str): Markdown source to scan.
        start (int): Zero-based position of the opening delimiter.
        opening (str): Opening delimiter character.
        closing (str): Closing delimiter character.

    Returns:
        int: Zero-based position of the matching closing delimiter, or -1.
    """
    depth = 0
    index = start
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == "`":
            code_end = _code_span_end(text, index)
            if code_end is not None:
                index = code_end
                continue
        if char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return index
        index += 1
    return -1


def _find_links(text: str) -> list[MarkdownLink]:
    """Parse inline Markdown links outside code spans.

    Args:
        text (str): Markdown source to scan.

    Returns:
        list[MarkdownLink]: Links in source order, including nested delimiters.
    """
    links: list[MarkdownLink] = []
    index = 0
    while index < len(text):
        if text[index] == "`":
            code_end = _code_span_end(text, index)
            if code_end is not None:
                index = code_end
                continue
        if text[index] == "[":
            label_end = _matching_delimiter(text, index, "[", "]")
            if (
                label_end >= 0
                and label_end + 1 < len(text)
                and text[label_end + 1] == "("
            ):
                destination_end = _matching_delimiter(text, label_end + 1, "(", ")")
                if destination_end >= 0:
                    links.append(
                        MarkdownLink(
                            start=index,
                            end=destination_end + 1,
                            label=text[index + 1 : label_end],
                            destination=text[label_end + 2 : destination_end],
                            destination_start=label_end + 2,
                            destination_end=destination_end,
                        )
                    )
                    index = destination_end + 1
                    continue
        index += 1
    return links


def _find_code_spans(text: str) -> list[CodeSpan]:
    """Locate code spans and their content boundaries.

    Args:
        text (str): Markdown source to scan.

    Returns:
        list[CodeSpan]: (start, content start, content end, end) tuples in source order.
    """
    spans: list[CodeSpan] = []
    index = 0
    while index < len(text):
        if text[index] != "`":
            index += 1
            continue
        opening = BACKTICK_RUN.match(text, index)
        if opening is None:
            index += 1
            continue
        code_end = _code_span_end(text, index)
        if code_end is None:
            index = opening.end()
            continue
        closing_start = code_end - len(opening.group(0))
        spans.append((index, opening.end(), closing_start, code_end))
        index = code_end
    return spans


def _is_intraword_delimiter(text: str, start: int, end: int) -> bool:
    """Check whether an underscore run is literal intraword text.

    Args:
        text (str): Masked Markdown source to inspect.
        start (int): Zero-based start of the delimiter run.
        end (int): Exclusive end of the delimiter run.

    Returns:
        bool: True when alphanumeric characters surround the run.
    """
    return (
        start > 0
        and end < len(text)
        and text[start - 1].isalnum()
        and text[end].isalnum()
    )


def _emphasis_delimiters(entry: str) -> set[int]:
    """Locate paired emphasis delimiters, leaving literal marker characters visible.

    Args:
        entry (str): One changelog entry to inspect.

    Returns:
        set[int]: Zero-based source positions of paired emphasis delimiters.
    """
    masked = list(entry)
    for start, _, _, end in _find_code_spans(entry):
        masked[start:end] = " " * (end - start)
    for link in _find_links(entry):
        masked[link.destination_start : link.destination_end] = " " * (
            link.destination_end - link.destination_start
        )
    text = "".join(masked)
    open_runs: dict[str, list[tuple[int, int]]] = {"*": [], "_": [], "~": []}
    delimiters: set[int] = set()
    for match in re.finditer(r"\*+|_+|~+", text):
        start, end = match.span()
        marker = match.group(0)[0]
        length = end - start
        if marker == "~" and length != 2:
            continue
        if start > 0 and text[start - 1] == "\\":
            continue
        before = text[start - 1] if start > 0 else " "
        after = text[end] if end < len(text) else " "
        can_open = not after.isspace()
        can_close = not before.isspace()
        if marker == "_" and _is_intraword_delimiter(text, start, end):
            can_open = False
            can_close = False
        stack = open_runs[marker]
        paired = False
        if can_close:
            for open_index in range(len(stack) - 1, -1, -1):
                open_start, open_end = stack[open_index]
                if open_end - open_start == length:
                    stack.pop(open_index)
                    delimiters.update(range(open_start, open_end))
                    delimiters.update(range(start, end))
                    paired = True
                    break
        if can_open and not paired:
            stack.append((start, end))
    return delimiters


def _visible_source(entry: str) -> str:
    """Remove invisible Markdown syntax while retaining visible source characters.

    Link destination contents are removed without removing link labels or any
    square brackets and parentheses. Code-span delimiters and emphasis markers
    outside code spans are removed; code-span content remains unchanged.

    Args:
        entry (str): One changelog entry, optionally with joined continuations.

    Returns:
        str: Normalized visible-source text used for the code-point measurement.
    """
    code_by_start = {span[0]: span for span in _find_code_spans(entry)}
    destinations = {
        link.destination_start: link.destination_end for link in _find_links(entry)
    }
    emphasis_delimiters = _emphasis_delimiters(entry)
    visible: list[str] = []
    index = 0
    while index < len(entry):
        code_span = code_by_start.get(index)
        if code_span is not None:
            _, content_start, content_end, code_end = code_span
            visible.append(entry[content_start:content_end])
            index = code_end
            continue
        destination_end = destinations.get(index)
        if destination_end is not None and destination_end > index:
            index = destination_end
            continue
        if index not in emphasis_delimiters:
            visible.append(entry[index])
        index += 1
    return re.sub(r"\s+", " ", "".join(visible)).strip()


def visible_source_length(entry: str) -> int:
    """Measure an entry in visible-source Unicode code points.

    Args:
        entry (str): One changelog entry, optionally with joined continuations.

    Returns:
        int: Number of Unicode code points after Markdown normalization.
    """
    return len(_visible_source(entry))


def _has_open_parenthesis(text: str, end: int) -> bool:
    """Check whether an outer parenthesis remains open before a link.

    Args:
        text (str): Complete changelog entry.
        end (int): Zero-based position before the final link label.

    Returns:
        bool: True when an unmatched opening parenthesis precedes the link.
    """
    prefix = text[:end]
    ignored = [(link.start, link.end) for link in _find_links(prefix)]
    ignored.extend((span[0], span[3]) for span in _find_code_spans(prefix))
    ignored.sort(key=lambda span: (span[0], -span[1]))
    balance = 0
    index = 0
    interval = 0
    while index < len(prefix):
        while interval < len(ignored) and ignored[interval][1] <= index:
            interval += 1
        if interval < len(ignored) and ignored[interval][0] == index:
            index = ignored[interval][1]
            interval += 1
            continue
        char = prefix[index]
        if char == "(":
            balance += 1
        elif char == ")" and balance > 0:
            balance -= 1
        index += 1
    return balance > 0


def _final_link_error(entry: str) -> str | None:
    """Validate the final ticket or pull request link and its suffix.

    Args:
        entry (str): One changelog entry, optionally with joined continuations.

    Returns:
        str | None: An error message when the final link is invalid, otherwise None.
    """
    links = _find_links(entry)
    if not links:
        return "entry must end with a final Markdown ticket or pull request link"
    link = links[-1]
    is_image = link.start > 0 and entry[link.start - 1] == "!"
    if is_image or not TICKET_OR_PR_DESTINATION.search(link.destination):
        return "entry must end with a final Markdown ticket or pull request link"
    suffix = entry[link.end :].rstrip()
    valid_suffix = suffix == "" or (
        suffix == ")" and _has_open_parenthesis(entry, link.start)
    )
    if not valid_suffix:
        return "entry must end with a final Markdown ticket or pull request link; text or punctuation after the final link is not allowed"
    return None


def entry_errors(content: str) -> list[str]:
    """Return layout, visible-length, and final-link errors for all entries.

    Every entry in Unreleased and every release section is in scope. Continuation
    lines are joined with one space only for the diagnostic length measurement;
    their physical presence remains an independent violation.

    Args:
        content (str): Changelog content to scan.

    Returns:
        list[str]: One or more error messages per invalid entry.
    """
    errors: list[str] = []
    lines = content.splitlines()
    in_scope = False
    index = 0
    while index < len(lines):
        line = lines[index]
        heading = SECTION_HEADING.match(line)
        if heading:
            name = heading.group(1)
            in_scope = (
                name.lower() == "unreleased" or RELEASE_NAME.match(name) is not None
            )
            index += 1
            continue
        if in_scope and line.startswith("- "):
            entry_lines = [line]
            next_index = index + 1
            while next_index < len(lines):
                next_line = lines[next_index]
                if next_line.startswith((" ", "\t")) and next_line.strip():
                    entry_lines.append(next_line)
                    next_index += 1
                    continue
                if not next_line.strip():
                    continuation_index = next_index + 1
                    while (
                        continuation_index < len(lines)
                        and not lines[continuation_index].strip()
                    ):
                        continuation_index += 1
                    if (
                        continuation_index < len(lines)
                        and lines[continuation_index].startswith((" ", "\t"))
                        and lines[continuation_index].strip()
                    ):
                        next_index = continuation_index
                        continue
                    break
                if (
                    next_line.startswith(("- ", "* ", "+ ", "<!--", "```", "~~~", "|"))
                    or re.match(r"^#{1,6}\s", next_line)
                    or re.match(r"^\[[^]]+\]:", next_line)
                    or re.match(r"^\d+[.)]\s+", next_line)
                    or re.match(r"^(?:=+|-{3,})\s*$", next_line)
                ):
                    break
                entry_lines.append(next_line)
                next_index += 1
            entry = " ".join(part.strip() for part in entry_lines)
            if len(entry_lines) != 1:
                errors.append(
                    f"entry must occupy exactly one physical Markdown source line; continuation lines are not allowed: "
                    f"{line[:60]} (EG-DOC-41)"
                )
            length = visible_source_length(entry)
            if length > MAX_VISIBLE_CODE_POINTS:
                errors.append(
                    f"entry is {length} visible-source code points, at most {MAX_VISIBLE_CODE_POINTS} allowed: "
                    f"{line[:60]} (EG-DOC-41)"
                )
            final_link_error = _final_link_error(entry)
            if final_link_error is not None:
                errors.append(f"{final_link_error}: {line[:60]} (EG-DOC-41)")
            index = next_index
            continue
        index += 1
    return errors


_resolve_yaml_key = project_version._resolve_yaml_key
_resolve_toml_path = project_version._resolve_toml_path
_resolve_cfg_key = project_version._resolve_cfg_key
_resolve_python_version = project_version._resolve_python_version
_strip_namespace = project_version._strip_namespace
_resolve_xml_path = project_version._resolve_xml_path
_resolve_gradle_version = project_version._resolve_gradle_version
_resolve_properties_version = project_version._resolve_properties_version
_resolve_project_version = project_version.resolve_project_version


def _parse_version(version: str) -> tuple[int, int, int, str | None]:
    """Parse a version string into (major, minor, patch, prerelease or None).

    Accepts both SemVer (`X.Y.Z-prerelease`) and PEP 440 (`X.Y.Z.devN`)
    non-final forms. A suffix-less `X.Y.Z` is a final release.

    Args:
        version (str): Version string.

    Returns:
        tuple[int, int, int, str | None]: (major, minor, patch, prerelease), where
            prerelease is None for a plain final release version.

    Raises:
        ValueError: When the version is not a valid X.Y.Z with optional suffix.
    """
    match = VERSION_STRING.match(version)
    if match is None:
        raise ValueError(
            f"invalid version {version!r} (expected X.Y.Z with optional non-final suffix)"
        )
    return int(match.group(1)), int(match.group(2)), int(match.group(3)), match.group(4)


def _is_valid_calendar_date(date_str: str) -> bool:
    """Check whether a string is a valid YYYY-MM-DD calendar date.

    Args:
        date_str (str): Date string in YYYY-MM-DD format.

    Returns:
        bool: True when the date exists in the Gregorian calendar.
    """
    try:
        parts = date_str.split("-")
        if len(parts) != 3:
            return False
        year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
        date(year, month, day)
        return True
    except (ValueError, IndexError):
        return False


def changelog_errors(content: str, current_version: str) -> list[str]:
    """Return Keep-a-Changelog structure and entry errors for a changelog document.

    The top section must agree with the resolved project version state: dev
    versions (SemVer prerelease or PEP 440 non-final) require `## [Unreleased]`
    at the top with all six categories; final release versions require a
    matching dated `## [X.Y.Z] - YYYY-MM-DD` top section and no `Unreleased`
    section anywhere. Every other combination fails closed.

    Args:
        content (str): Changelog content to validate.
        current_version (str): Resolved project version.

    Returns:
        list[str]: Structure errors plus entry errors from every release section.
    """
    errors = []
    try:
        major, minor, patch, prerelease = _parse_version(current_version)
    except ValueError as parse_error:
        return [
            f"invalid project version {current_version!r}: {parse_error} (EG-DOC-41)"
        ]
    is_dev = prerelease is not None

    headings = [
        (m.group(1), m.group(2), m.start()) for m in FULL_HEADING.finditer(content)
    ]
    if not headings:
        return ["no section headings found (EG-DOC-41)"]
    top_name, top_date, top_pos = headings[0]

    if is_dev:
        if top_name.lower() != "unreleased":
            errors.append(
                f"dev state (project version {current_version}) requires '## [Unreleased]' as the top section, "
                f"found '## [{top_name}]' (EG-DOC-41)"
            )
        else:
            next_pos = headings[1][2] if len(headings) > 1 else len(content)
            section = content[top_pos:next_pos]
            for category in CATEGORIES:
                if not re.search(rf"^### {category}\s*$", section, re.MULTILINE):
                    errors.append(
                        f"Unreleased section misses category '### {category}' (EG-DOC-41)"
                    )
        for name, _, _ in headings[1:]:
            if name.lower() == "unreleased":
                errors.append(
                    f"Unreleased section must appear only at the top, found additional '## [{name}]' (EG-DOC-41)"
                )
    else:
        expected_version = f"{major}.{minor}.{patch}"
        version_match = re.match(r"^(\d+)\.(\d+)\.(\d+)$", top_name)
        if version_match is None:
            errors.append(
                f"release state (project version {current_version}) requires top section "
                f"'## [{expected_version}] - YYYY-MM-DD', found '## [{top_name}]' (EG-DOC-41)"
            )
        else:
            h_major, h_minor, h_patch = (int(g) for g in version_match.groups())
            if (h_major, h_minor, h_patch) != (major, minor, patch):
                errors.append(
                    f"top release section version {h_major}.{h_minor}.{h_patch} does not match "
                    f"project version {expected_version} (EG-DOC-41)"
                )
            if top_date is None:
                errors.append(
                    f"release state requires a dated top section '## [{expected_version}] - YYYY-MM-DD', "
                    f"found '## [{top_name}]' without a date (EG-DOC-41)"
                )
            elif not _is_valid_calendar_date(top_date):
                errors.append(
                    f"top release section has invalid calendar date '{top_date}' (EG-DOC-41)"
                )
        for name, _, _ in headings:
            if name.lower() == "unreleased":
                errors.append(
                    f"Unreleased section is not allowed in release state (project version {current_version}) (EG-DOC-41)"
                )

    versions = [
        (int(m.group(1)), int(m.group(2)), int(m.group(3)))
        for m in VERSION_HEADING.finditer(content)
    ]
    if versions and versions != sorted(versions, reverse=True):
        errors.append("release sections are not newest first (EG-DOC-41)")
    errors.extend(entry_errors(content))
    return errors


def main() -> int:
    """Check CHANGELOG.md against the Keep a Changelog structure and EG-DOC-41.

    Returns:
        int: 0 when the changelog is valid, 1 on findings, 2 when a file cannot be read.
    """
    root = (
        Path(__file__).resolve().parents[3]
    )  # .github/workflows/tools/<file>.py -> repository root
    try:
        with open(root / CHANGELOG, encoding="utf-8") as changelog_file:
            content = changelog_file.read()
    except OSError as read_error:
        print(f"ERROR: cannot read {CHANGELOG}: {read_error}")
        return 2
    try:
        current_version = _resolve_project_version(root)
    except RuntimeError as config_error:
        print(f"ERROR: {config_error}")
        return 2
    errors = changelog_errors(content, current_version)
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        return 1
    print("Changelog follows Keep a Changelog and EG-DOC-41.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
