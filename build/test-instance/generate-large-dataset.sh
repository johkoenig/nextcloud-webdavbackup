#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# Generates a configurable large synthetic dataset on a local test instance
# for performance measurement (issue #68). Synthetic data only.
#
# Files are written through each synthetic user's real WebDAV endpoint so
# server-side encryption is handled exactly as in production.
#
# Usage: ./generate-large-dataset.sh [compose-project] [compose-file] [port]
# Env:   NC_PERF_FILE_COUNT   files per user       (default: 1000)
#        NC_PERF_FILE_SIZE_KB size per file in KiB  (default: 4)
#        NC_PERF_USER         target user           (default: testuser1)
set -euo pipefail
cd "$(dirname "$0")"

project="${1:-test-instance}"
file="${2:-docker-compose.nc34.yml}"
port="${3:-8080}"
file_count="${NC_PERF_FILE_COUNT:-1000}"
file_size_kb="${NC_PERF_FILE_SIZE_KB:-4}"
perf_user="${NC_PERF_USER:-testuser1}"

if ! [[ "$file_count" =~ ^[0-9]+$ ]] || (( file_count < 1 )); then
  echo "ERROR: NC_PERF_FILE_COUNT must be a positive integer" >&2
  exit 1
fi
if ! [[ "$file_size_kb" =~ ^[0-9]+$ ]] || (( file_size_kb < 1 )); then
  echo "ERROR: NC_PERF_FILE_SIZE_KB must be a positive integer" >&2
  exit 1
fi

compose=(docker compose -f "$file" -p "$project")
user_base="http://localhost:${port}/remote.php/dav/files/${perf_user}"
auth="${perf_user}:${perf_user}-pass"

echo "Generating ${file_count} files à ${file_size_kb} KiB for ${perf_user}..."

# Build one synthetic payload of the configured size, reused for every file.
payload="/tmp/wdb-perf-payload.bin"
head -c "$((file_size_kb * 1024))" /dev/urandom | base64 > "$payload"
# Trim to exactly the target size after base64 expansion.
head -c "$((file_size_kb * 1024))" "$payload" > "${payload}.tmp"
mv "${payload}.tmp" "$payload"

batch_dir="perf-batch"
code=$(curl -s --max-time 20 -u "$auth" -X MKCOL \
  -o /dev/null -w '%{http_code}' "$user_base/$batch_dir")
if [[ "$code" != "201" && "$code" != "405" ]]; then
  echo "ERROR: could not create $batch_dir collection (HTTP $code)" >&2
  rm -f "$payload"
  exit 1
fi

start=$(date +%s)
for i in $(seq 1 "$file_count"); do
  name=$(printf 'file-%04d.txt' "$i")
  code=$(curl -s --max-time 30 -u "$auth" -X PUT \
    --data-binary @"$payload" \
    -o /dev/null -w '%{http_code}' "$user_base/$batch_dir/$name")
  if [[ "$code" != "201" && "$code" != "204" ]]; then
    echo "ERROR: upload failed for $name (HTTP $code)" >&2
    rm -f "$payload"
    exit 1
  fi
  if (( i % 100 == 0 )); then
    echo "  ... $i/$file_count uploaded"
  fi
done
end=$(date +%s)
rm -f "$payload"

echo "Done: ${file_count} files à ${file_size_kb} KiB uploaded in $((end - start))s."
