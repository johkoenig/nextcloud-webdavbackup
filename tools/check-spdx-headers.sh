#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
# Verifies that every comment-capable tracked file carries both SPDX headers
# (EG-LIC-04): SPDX-License-Identifier and SPDX-FileCopyrightText. Exempt are
# formats without comment syntax (JSON manifests, composer.lock,
# .guidelines-version) and the verbatim LICENSE text. Runs as a CI step and as
# a pre-commit hook (.githooks/pre-commit, activate with: git config
# core.hooksPath .githooks).
set -euo pipefail

status=0
while IFS= read -r f; do
  case "$f" in
    *.json|composer.lock|package-lock.json|LICENSE|.guidelines-version|js/*)
      # exempt: no comment syntax, verbatim license text, or generated build output
      continue
      ;;
  esac
  case "$f" in
    *.md|*.yaml|*.yml|*.toml|*.xml|*.php|*.py|*.sh|*.bash|*.js|*.vue|*.ts|*.css|*.scss|*.svg|.gitignore|.gitattributes|.editorconfig|.eslintrc.js|.stylelintrc.js|.github/CODEOWNERS|.githooks/*)
      if ! head -n 10 "$f" | grep -q 'SPDX-License-Identifier:'; then
        echo "missing SPDX-License-Identifier: $f"
        status=1
      fi
      if ! head -n 10 "$f" | grep -q 'SPDX-FileCopyrightText:'; then
        echo "missing SPDX-FileCopyrightText: $f"
        status=1
      fi
      ;;
    *)
      echo "unclassified file, add it to the map or the exempt list: $f"
      status=1
      ;;
  esac
done < <(git ls-files)

if [ "$status" -eq 0 ]; then
  echo "SPDX headers OK"
fi
exit "$status"
