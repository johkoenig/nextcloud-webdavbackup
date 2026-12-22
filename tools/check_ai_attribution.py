# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check AI attribution consistency in commits (EG-GIT-21).

Rules checked for every commit in the range:

Variant A — human developer is the Author (git metadata):
  - An "Assisted-by: <model>" line names the specific model (Nextcloud-compatible).
  - An AI tool must NOT be credited as Co-Author (deprecated format).
  - An "AI: <model>" line must NOT be present (that format is for Variant B).

Variant B — AI tool is the Author (git metadata):
  - A Co-Authored-By trailer must name the human operator.
  - An "AI: <model>" line must name the specific model.
  - An "Assisted-by:" line must NOT be present (that format is for Variant A).

Without AI assistance no authorship trailers are added.

Usage: python3 tools/check_ai_attribution.py <base-sha> <head-sha>
"""

import re
import subprocess
import sys

AI_TOOL_EMAIL_PATTERNS = (
    r"vibe@mistral\.ai",
    r"copilot@github\.com",
    r"noreply@anthropic\.com",
    r"noreply@openai\.com",
)
AI_TOOL_NAME_PATTERNS = (
    r"Mistral Vibe",
    r"Vibe Agent",
    r"GitHub Copilot",
    r"Claude",
    r"ChatGPT",
    r"Cursor",
    r"Windsurf",
)


def get_commits(base_sha: str, head_sha: str) -> list[tuple[str, str, str]]:
    """Return (author name, author email, message) for commits in base..head."""
    result = subprocess.run(
        ["git", "log", "--format=%an%x1f%ae%x1f%B%x1e", f"{base_sha}..{head_sha}"],
        capture_output=True,
        text=True,
        check=True,
    )
    commits = []
    for record in result.stdout.split("\x1e"):
        if not record.strip():
            continue
        parts = record.split("\x1f", 2)
        if len(parts) != 3:
            continue
        name, email, message = parts
        commits.append((name.strip(), email.strip(), message.strip()))
    return commits


def matches_ai_tool(name: str, email: str) -> bool:
    """Return whether a name/email pair belongs to a known AI tool."""
    for pattern in AI_TOOL_EMAIL_PATTERNS:
        if re.search(pattern, email, re.IGNORECASE):
            return True
    for pattern in AI_TOOL_NAME_PATTERNS:
        if re.search(pattern, name, re.IGNORECASE):
            return True
    return False


def has_ai_coauthor(message: str) -> bool:
    """Return whether the message credits a known AI tool as Co-Author."""
    coauthor_pattern = re.compile(r"Co-Authored-By:\s*(.+?)\s*<(.+?)>", re.IGNORECASE)
    for match in coauthor_pattern.finditer(message):
        if matches_ai_tool(match.group(1), match.group(2)):
            return True
    return False


def has_any_coauthor(message: str) -> bool:
    """Return whether the message has any Co-Authored-By trailer."""
    return bool(re.search(r"^Co-Authored-By:", message, re.MULTILINE | re.IGNORECASE))


def has_ai_model_line(message: str) -> bool:
    """Return whether the message has an 'AI: <model>' line."""
    return bool(re.search(r"^AI:\s*\S+", message, re.MULTILINE | re.IGNORECASE))


def has_assisted_by_line(message: str) -> bool:
    """Return whether the message has an 'Assisted-by: <model>' line."""
    return bool(re.search(r"^Assisted-by:\s*\S+", message, re.MULTILINE | re.IGNORECASE))


def evaluate_commit(author_name: str, author_email: str, message: str) -> list[str]:
    """Return the EG-GIT-21 errors for a single commit."""
    errors = []
    author_is_ai = matches_ai_tool(author_name, author_email)
    ai_coauthor = has_ai_coauthor(message)
    any_coauthor = has_any_coauthor(message)
    ai_line = has_ai_model_line(message)
    assisted_by = has_assisted_by_line(message)

    if author_is_ai:
        # Variant B: AI tool is the Author.
        # Requires: Co-Authored-By (human) + AI: <model> line.
        if not any_coauthor:
            errors.append("AI tool is the Author but no Co-Authored-By trailer names the human operator")
        if not ai_line:
            errors.append("AI tool is the Author but no 'AI: <model>' line")
        if assisted_by:
            errors.append("AI tool is the Author but 'Assisted-by:' found; use 'AI: <model>' for Variant B")
    else:
        # Variant A: human developer is the Author.
        # AI-assisted commits use 'Assisted-by: <model>' (Nextcloud-compatible).
        # The old format (AI tool as Co-Author + 'AI:' line) is deprecated.
        if ai_coauthor:
            errors.append("AI tool credited as Co-Author; use 'Assisted-by: <model>' for Variant A")
        if ai_line:
            errors.append("'AI: <model>' line found but human is Author; use 'Assisted-by: <model>' for Variant A")

    return errors


def main() -> int:
    """Validate AI attribution for every commit in the given range."""
    if len(sys.argv) != 3:
        print("Usage: check_ai_attribution.py <base-sha> <head-sha>")
        return 2
    base_sha, head_sha = sys.argv[1], sys.argv[2]
    errors = 0
    for author_name, author_email, message in get_commits(base_sha, head_sha):
        first_line = message.splitlines()[0] if message.splitlines() else ""
        for error in evaluate_commit(author_name, author_email, message):
            print(f"ERROR: {error}: {first_line[:72]}")
            errors += 1
    if errors:
        print(f"{errors} AI attribution error(s) found. See EG-GIT-21.")
        return 1
    print("AI attribution check passed (EG-GIT-21).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
