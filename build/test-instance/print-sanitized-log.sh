#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
set -euo pipefail

if [[ "${1:-}" == "--nextcloud-exceptions" ]]; then
  if [[ $# -ne 2 || ! -f "$2" ]]; then
    echo "Usage: $0 --nextcloud-exceptions <log-file>" >&2
    exit 2
  fi
  filtered=$(mktemp)
  trap 'rm -f "$filtered"' EXIT
  python3 - "$2" > "$filtered" <<'PY'
import json
import sys
from pathlib import Path

for line in Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace").splitlines():
    try:
        row = json.loads(line)
    except json.JSONDecodeError:
        continue
    if not isinstance(row, dict):
        continue
    candidates = [row]
    data = row.get("data")
    if isinstance(data, dict):
        candidates.append(data)
    for candidate in candidates:
        exception = candidate.get("exception")
        message = candidate.get("message")
        if isinstance(exception, str) and isinstance(message, str):
            print(f"{exception}: {message}")
PY
  set -- "$filtered"
fi

if [[ $# -ne 1 || ! -f "$1" ]]; then
  echo "Usage: $0 <log-file>" >&2
  exit 2
fi

if grep -Eiq 'argon2id|\$2[ayb]\$|basic_auth_password_hash|regression-test-password|testuser[0-9]+-pass|spike-test-password|admin / admin|BEGIN [A-Z ]*PRIVATE KEY|Authorization:[[:space:]]*Basic|Set-Cookie:|"(authorization|cookie|privateKey|publicKey|pass|password|passwd|token|secret|hash)"[[:space:]]*:|^[[:space:]]*(pass|password|passwd|token|secret|hash)[[:space:]]*[:=]' "$1"; then
  echo "Sensitive material detected; log suppressed."
  exit 1
fi

cat "$1"
