#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# Measures PROPFIND/GET/HEAD response times against the backup endpoint
# with a large synthetic dataset (issue #68). Run generate-large-dataset.sh
# first to populate the instance.
#
# Usage: ./performance-test.sh [compose-project] [compose-file] [port]
# Env:   NC_PERF_USER          target user      (default: testuser1)
#        NC_PERF_HANDLE        backup handle    (default: regression-handle)
#        NC_PERF_PASSWORD      backup password  (default: regression-test-password)
#        NC_PERF_MAX_PROPFIND_S  max acceptable PROPFIND seconds (default: 5)
#        NC_PERF_MAX_MANIFEST_S  max acceptable manifest GET seconds (default: 10)
#
# Exit code: 0 if all probes are within their thresholds, 1 otherwise.
set -euo pipefail
cd "$(dirname "$0")"

project="${1:-test-instance}"
file="${2:-docker-compose.nc34.yml}"
port="${3:-8080}"
perf_user="${NC_PERF_USER:-testuser1}"
handle="${NC_PERF_HANDLE:-regression-handle}"
password="${NC_PERF_PASSWORD:-regression-test-password}" # secrets-scan: allow (synthetic fixture)
max_propfind_s="${NC_PERF_MAX_PROPFIND_S:-5}"
max_manifest_s="${NC_PERF_MAX_MANIFEST_S:-10}"

base="http://localhost:${port}/remote.php/webdavbackup/dav"
failures=0

record() {
  echo "$1"
  if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
    printf '%s\n' "$1" >> "$GITHUB_STEP_SUMMARY"
  fi
}

# probe <label> <method> <path> <depth> <max-seconds>
probe() {
  local label="$1" method="$2" path="$3" depth="$4" max_s="$5"
  local args=(-s -o /dev/null --max-time 120 -u "${handle}:${password}" -w '%{http_code} %{time_total}')
  if [[ "$method" == "PROPFIND" ]]; then
    args+=(-X PROPFIND -H "Depth: ${depth}"
      -H 'Content-Type: application/xml; charset=utf-8'
      --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><allprop/></propfind>')
  elif [[ "$method" == "HEAD" ]]; then
    args+=(-I)
  fi
  local result code elapsed ok
  result=$(curl "${args[@]}" "${base}${path}" 2>/dev/null) || true
  code="${result%% *}"
  elapsed="${result##* }"
  ok="OK"
  if [[ "$code" == "000" ]]; then
    ok="FAIL (timeout)"
    failures=$((failures + 1))
  elif (( $(echo "$elapsed > $max_s" | bc -l) )); then
    ok="FAIL (>${max_s}s)"
    failures=$((failures + 1))
  fi
  printf '%-52s code=%-4s time=%-8ss %s\n' "$label" "$code" "$elapsed" "$ok"
  record "perf: ${label} -> HTTP ${code} in ${elapsed}s (threshold ${max_s}s): ${ok}"
}

echo "=== Performance probes against ${base} (user: ${perf_user}) ==="
echo ""

probe "PROPFIND / (Depth: 0)"          PROPFIND "/"                          0 "$max_propfind_s"
probe "PROPFIND / (Depth: 1, allprop)"  PROPFIND "/"                          1 "$max_propfind_s"
probe "PROPFIND /files/ (Depth: 1)"     PROPFIND "/files/"                    1 "$max_propfind_s"
probe "PROPFIND /files/${perf_user}/ (Depth: 0)" PROPFIND "/files/${perf_user}/" 0 "$max_propfind_s"
probe "PROPFIND /files/${perf_user}/ (Depth: 1, allprop)" PROPFIND "/files/${perf_user}/" 1 "$max_propfind_s"
probe "PROPFIND /files/${perf_user}/data/ (Depth: 1)" PROPFIND "/files/${perf_user}/data/" 1 "$max_propfind_s"
probe "PROPFIND /files/${perf_user}/data/perf-batch/ (Depth: 1)" PROPFIND "/files/${perf_user}/data/perf-batch/" 1 "$max_propfind_s"
probe "GET /files/${perf_user}/manifest.json"  GET "/files/${perf_user}/manifest.json" 0 "$max_manifest_s"
probe "HEAD /files/${perf_user}/manifest.json" HEAD "/files/${perf_user}/manifest.json" 0 "$max_manifest_s"
probe "GET /manifest.json (global)"     GET "/manifest.json"                 0 "$max_manifest_s"
probe "GET /files/manifest.json (app)"  GET "/files/manifest.json"           0 "$max_manifest_s"

echo ""
if [[ "$failures" -eq 0 ]]; then
  record "perf: all probes within thresholds"
  echo "All probes within thresholds."
else
  record "perf: ${failures} probe(s) exceeded thresholds"
  echo "${failures} probe(s) exceeded thresholds." >&2
  exit 1
fi
