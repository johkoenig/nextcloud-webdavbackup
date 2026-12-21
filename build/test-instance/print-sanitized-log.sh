#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
set -euo pipefail

if [[ $# -ne 1 || ! -f "$1" ]]; then
  echo "Usage: $0 <log-file>" >&2
  exit 2
fi

if grep -Eiq 'argon2id|\$2[ayb]\$|basic_auth_password_hash|regression-test-password|testuser[0-9]+-pass|spike-test-password|admin / admin|BEGIN [A-Z ]*PRIVATE KEY|Authorization:[[:space:]]*Basic|Set-Cookie:|"(authorization|cookie|privateKey|publicKey|pass|password|passwd|token|secret|hash)"[[:space:]]*:|^[[:space:]]*(pass|password|passwd|token|secret|hash)[[:space:]]*[:=]' "$1"; then
  echo "Sensitive material detected; log suppressed."
  exit 1
fi

cat "$1"
