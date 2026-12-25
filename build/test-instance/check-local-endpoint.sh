#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# Read-only PROPFIND/GET probes against a deployed local Docker test instance.
# Makes no changes; safe to run against a running instance. Requires curl on
# the machine running this script (not inside the container).
#
# Usage: ./check-local-endpoint.sh [base-url]
# Env:   HANDLE    backup handle              (default: backup)
#        PASSWORD  backup password            (default: backup-test-password)
#        TIMEOUT   per-probe timeout in s     (default: 30)
#        USER      test user for home probes  (default: testuser1)
#
# Exit code: 0 if every probe returned its expected status, 1 otherwise.
# Timeouts (curl code 000) are reported as WARN and count as deviations.
set -u

base="${1:-${BASE_URL:-https://localhost:34443}}"
handle="${HANDLE:-backup}"
password="${PASSWORD:-backup-test-password}" # secrets-scan: allow (synthetic fixture)
timeout="${TIMEOUT:-30}"
user="${USER:-testuser1}"
base="${base%/}"

failures=0

probe() {
  # probe <label> <expected> <method> <path> <depth> <auth 0|1> [timeout]
  local label="$1" expected="$2" method="$3" path="$4" depth="$5" auth="$6" tmo="${7:-$timeout}"
  local args=(-s -k -o /dev/null --max-time "$tmo" -X "$method" -w '%{http_code} %{time_total}')
  if [ "$method" = "PROPFIND" ]; then
    args+=(-H "Depth: $depth")
  fi
  if [ "$auth" = "1" ]; then
    args+=(-u "$handle:$password")
  fi
  local result code elapsed status
  result=$(curl "${args[@]}" "$base$path" 2>/dev/null) || true
  code="${result%% *}"
  elapsed="${result##* }"
  status="OK"
  if [ "$code" = "000" ]; then
    status="WARN (no HTTP response; see time column: ~0s = refused, ~${tmo}s = timeout)"
    failures=$((failures + 1))
  elif [ "$code" != "$expected" ]; then
    status="FAIL (expected $expected)"
    failures=$((failures + 1))
  fi
  printf '%-48s code=%-4s time=%-8s %s\n' "$label" "$code" "${elapsed}s" "$status"
}

echo "Probing $base (read-only, home probes for user: $user)"
echo
probe "root without credentials"              401 PROPFIND "/remote.php/webdavbackup/dav/" 0 0
probe "root, Depth 0"                         207 PROPFIND "/remote.php/webdavbackup/dav/" 0 1
probe "root, Depth 1"                         207 PROPFIND "/remote.php/webdavbackup/dav/" 1 1
probe "global manifest.json (GET)"            200 GET      "/remote.php/webdavbackup/dav/manifest.json" 0 1
probe "files/, Depth 1"                       207 PROPFIND "/remote.php/webdavbackup/dav/files/" 1 1
probe "files/$user/, Depth 0 (getMTime)"      207 PROPFIND "/remote.php/webdavbackup/dav/files/$user/" 0 1
probe "files/$user/, Depth 1 (manifest props)" 207 PROPFIND "/remote.php/webdavbackup/dav/files/$user/" 1 1 "$((timeout * 2))"
probe "files/$user/data/, Depth 0"            207 PROPFIND "/remote.php/webdavbackup/dav/files/$user/data/" 0 1
probe "files/$user/data/, Depth 1 (listing)"  207 PROPFIND "/remote.php/webdavbackup/dav/files/$user/data/" 1 1 "$((timeout * 2))"
probe "files/$user/manifest.json (GET)"       200 GET      "/remote.php/webdavbackup/dav/files/$user/manifest.json" 0 1 "$((timeout * 4))"
probe "files/$user/data/documents/readme.txt" 207 PROPFIND "/remote.php/webdavbackup/dav/files/$user/data/documents/readme.txt" 0 1
probe "unprefixed service root reserved"      404 PROPFIND "/remote.php/webdavbackup/" 0 1
probe "unprefixed files/ reserved"            404 PROPFIND "/remote.php/webdavbackup/files/" 1 1

echo
if [ "$failures" -eq 0 ]; then
  echo "All probes returned their expected status."
else
  echo "$failures probe(s) deviated (see WARN/FAIL above)."
  exit 1
fi
