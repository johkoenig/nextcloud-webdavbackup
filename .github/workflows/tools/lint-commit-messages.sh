#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# Lints commit messages in a revision range against EG-DEV-10:
# known type, mandatory scope, header at most 72 characters, no trailing
# period, body separated by one blank line and wrapped at 160 characters.
# Merge commits are exempt (generated messages). Imperative mood and English
# are review conventions; the pipeline checks what is mechanically decidable.
# Usage: .github/workflows/tools/lint-commit-messages.sh <rev-range>   e.g. origin/main..HEAD
set -euo pipefail

range="${1:?usage: .github/workflows/tools/lint-commit-messages.sh <rev-range>}"

allowed_types='feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert'
header_re="^(${allowed_types})\([a-z0-9][a-z0-9-]*\): .+"
status=0

while IFS= read -r commit; do
  short=$(git log -1 --format=%h "$commit")
  header=$(git log -1 --format=%s "$commit")

  if [[ ! "$header" =~ $header_re ]]; then
    echo "$short: header needs '<type>(<scope>): <subject>' with a known type and mandatory scope: $header"
    status=1
  fi
  if (( ${#header} > 72 )); then
    echo "$short: header exceeds 72 characters (${#header}): $header"
    status=1
  fi
  if [[ "$header" == *. ]]; then
    echo "$short: header ends with a period: $header"
    status=1
  fi

  mapfile -t lines < <(git log -1 --format=%B "$commit")
  if (( ${#lines[@]} > 1 )) && [[ -n "${lines[1]}" ]]; then
    echo "$short: header and body must be separated by one blank line"
    status=1
  fi
  for line in "${lines[@]:1}"; do
    if (( ${#line} > 160 )); then
      echo "$short: body line exceeds 160 characters: $line"
      status=1
    fi
  done
done < <(git log --no-merges --format=%H "$range")

if [ "$status" -eq 0 ]; then
  echo "commit messages OK for range: $range"
fi
exit "$status"
