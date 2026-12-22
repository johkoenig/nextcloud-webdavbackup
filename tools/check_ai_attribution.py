# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check AI attribution consistency in commits (EG-GIT-21).

Rules checked for every commit in the range:
1. A known AI tool credited as Co-Author (Co-Authored-By trailer) requires an
   "AI: <model>" line in the commit message.
2. A known AI tool as commit Author (git metadata) requires an "AI: <model>"
   line and a Co-Authored-By trailer naming the human operator.
3. An "AI: <model>" line requires a known AI tool as Author or Co-Author.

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


def evaluate_commit(author_name: str, author_email: str, message: str) -> list[str]:
    """Return the EG-GIT-21 errors for a single commit."""
    errors = []
    author_is_ai = matches_ai_tool(author_name, author_email)
    ai_coauthor = has_ai_coauthor(message)
    model_line = has_ai_model_line(message)
    if ai_coauthor and not model_line:
        errors.append("AI tool credited as Co-Author but no 'AI: <model>' line")
    elif author_is_ai and not model_line:
        errors.append("AI tool is the Author but no 'AI: <model>' line")
    elif author_is_ai and not has_any_coauthor(message):
        errors.append("AI tool is the Author but no Co-Authored-By trailer names the human operator")
    elif model_line and not ai_coauthor and not author_is_ai:
        errors.append("'AI: <model>' line present but no AI tool is Author or Co-Author")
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
