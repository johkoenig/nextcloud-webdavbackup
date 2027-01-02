#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# Real-HTTP regression and optional rclone full-cycle test (issues #15/#23/#25/#60/#61/#62/#63/#68/#84).
# Runs against a fresh local test instance with synthetic data only.
#
# Verifies:
#   - app installs from the current checkout and enables via occ app:enable
#   - core::remote_webdavbackup is registered automatically from info.xml
#   - unconfigured backup account -> 401 (fail closed, tested before any
#     config is set because the fast config cache persists across occ calls)
#   - missing/wrong credentials -> 401 with WWW-Authenticate
#   - OPTIONS -> read-only Allow/DAV headers; HEAD -> metadata without a body
#   - valid PROPFIND -> 207 with exact root/app/user child sets below files/
#   - DAV tree served below /dav/; every unprefixed service-root path -> 404
#     without data, even with valid credentials (issue #84)
#   - old user-centric paths and encoded traversal -> 404 without content or 5xx
#   - global/app/user JSON manifests (v2, O(1) metadata) -> exact schema and
#     source totals (totalBytes); no per-file inventory (issue #68)
#   - per-user encrypted app/user manifests -> 403; global app list remains readable
#   - unencrypted/master-key GET -> 200 with byte-identical content (cmp)
#   - per-user encrypted GET and per-file metadata -> 403 with unsupported-encryption header
#   - Range -> exact partial content; invalid Range -> 416
#   - PUT/DELETE/MKCOL/PROPPATCH/COPY/MOVE/LOCK/UNLOCK -> 403
#   - RUN_RCLONE=1: complete file/directory/manifest inventory with SHA-256,
#     empty dirs, Unicode/reserved names, zero-change user-data and single-file
#     modification pulls plus on-demand manifest refreshes
#   - NC_LARGE_FILE_BYTES: streamed full GET, HEAD, and exact Range responses
#   - owner, SSE, deleted-home, and trash/version measurements
#   - direct entry point call -> 401 with credentials (core intercepts) /
#     404 without credentials (guard); fail closed, no 5xx
#   - old app-route URL (both variants) -> 404 (no data access, no 5xx)
#
# Usage: ./regression-test.sh [compose-project] [compose-file] [port] [mode]
#   compose-project: compose project name (default: test-instance, matching
#                    the directory name Compose uses when -p is omitted)
#   compose-file:    docker-compose.nc34.yml or docker-compose.nc35.yml
#   port:            host port of the instance (default: 8080)
#   encryption-mode: none, master (default), or per-user; recorded in results
#
# The container is resolved via 'docker compose ps -q nextcloud' so the
# script does not depend on the derived container name. NC 34 and NC 35 use
# their respective digest-pinned compose files from this repository or the
# pinned CI harness. The repo root is two levels up from this script.
set -euo pipefail
cd "$(dirname "$0")"

project="${1:-test-instance}"
file="${2:-docker-compose.nc34.yml}"
port="${3:-8080}"
encryption_mode="${4:-master}"
repo_root="$(cd ../.. && pwd)"

compose=(docker compose -f "$file" -p "$project")
service_base="http://localhost:${port}/remote.php/webdavbackup"
base="$service_base/dav"
old_base_index="http://localhost:${port}/index.php/apps/webdavbackup/dav"
old_base_pretty="http://localhost:${port}/apps/webdavbackup/dav/"
handle="regression-handle"
password="regression-test-password" # secrets-scan: allow (synthetic fixture)

run_occ() {
  "${compose[@]}" exec -T -u www-data nextcloud php occ "$@"
}

run_php() {
  docker exec -u www-data "$container" php -r "$1"
}

set_app_config() {
  local key="$1" value="$2"
  if ! run_occ config:app:set webdavbackup "$key" --value="$value" >/dev/null 2>&1; then
    echo "Failed to set a synthetic app config value" >&2
    return 1
  fi
  echo "ok: synthetic app config value set"
}

record_measurement() {
  echo "$1"
  if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
    printf '%s\n' "$1" >> "$GITHUB_STEP_SUMMARY"
  fi
}

fail() {
  echo "FAIL: $1" >&2
  exit 1
}

assert_status() {
  local expected="$1" actual="$2" description="$3"
  if [[ "$actual" != "$expected" ]]; then
    fail "$description: expected HTTP $expected, got $actual"
  fi
  echo "ok: $description -> HTTP $actual"
}

assert_no_server_error() {
  local actual="$1" description="$2"
  if [[ "$actual" == 5* ]]; then
    fail "$description: got HTTP $actual (5xx must never happen)"
  fi
}

assert_header() {
  local file="$1" name="$2" expected="$3" description="$4"
  local actual
  actual=$(awk -v name="$name" 'index(tolower($0), tolower(name) ":") == 1 { sub(/^[^:]*:[[:space:]]*/, ""); sub(/\r$/, ""); print; exit }' "$file")
  if [[ "$actual" != "$expected" ]]; then
    fail "$description: expected $name: $expected, got $actual"
  fi
  echo "ok: $description ($name: $actual)"
}

assert_head_has_no_body() {
  local headers="$1" output="$2" description="$3"
  if ! cmp -s "$headers" "$output"; then
    fail "$description: curl output contains data beyond the response headers"
  fi
  echo "ok: $description (no body beyond response headers)"
}

assert_byte_identity() {
  local expected_file="$1" actual_file="$2" description="$3"
  # EG-COD-52: data transfers are verified by byte-level comparison; shell
  # command substitution must not be used to establish byte identity.
  if ! cmp -s "$expected_file" "$actual_file"; then
    fail "$description: byte-level comparison failed (expected $expected_file, got $actual_file)"
  fi
  echo "ok: $description (byte-identical per cmp)"
}

assert_transfer_stats() {
  local log_file="$1" expected_bytes="$2" expected_transfers="$3" description="$4"
  python3 - "$log_file" "$expected_bytes" "$expected_transfers" "$description" <<'PY'
import json
import sys
from pathlib import Path

log_path, expected_bytes, expected_transfers, description = sys.argv[1:]
records = []
for line in Path(log_path).read_text(encoding="utf-8").splitlines():
    try:
        record = json.loads(line)
    except json.JSONDecodeError:
        continue
    if isinstance(record, dict) and isinstance(record.get("stats"), dict):
        records.append(record["stats"])
if not records:
    raise SystemExit(f"FAIL: {description}: no rclone transfer statistics found")
stats = records[-1]
actual = (stats.get("errors"), stats.get("bytes"), stats.get("transfers"))
expected = (0, int(expected_bytes), int(expected_transfers))
if actual != expected:
    raise SystemExit(f"FAIL: {description}: expected errors/bytes/transfers={expected}, got {actual}")
print(f"ok: {description} (errors=0, bytes={actual[1]}, transfers={actual[2]})")
PY
}

assert_rclone_manifest() {
  local expected_file="$1" destination="$2" description="$3"
  python3 - "$expected_file" "$destination" "$description" <<'PY'
import difflib
import hashlib
import json
import sys
from pathlib import Path

expected_path, destination, description = sys.argv[1:]
expected = [json.loads(line) for line in Path(expected_path).read_text(encoding="utf-8").splitlines() if line]
root = Path(destination)
manifest_paths = {row["path"] for row in expected if row.get("type") == "manifest"}
paths = sorted((path for path in root.rglob("*") if path.is_file() or path.is_dir()), key=lambda path: path.relative_to(root).as_posix())
actual = []
for path in paths:
    relative_path = path.relative_to(root).as_posix()
    if path.is_dir():
        actual.append({"path": relative_path, "type": "directory", "size": 0, "sha256": None})
        continue
    if relative_path in manifest_paths:
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload.pop("generated", None)
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        actual.append({
            "path": relative_path,
            "type": "manifest",
            "size": path.stat().st_size,
            "sha256": hashlib.sha256(canonical).hexdigest(),
        })
        continue
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    actual.append({
        "path": relative_path,
        "type": "file",
        "size": path.stat().st_size,
        "sha256": digest.hexdigest(),
    })
if actual != expected:
    expected_lines = [json.dumps(row, sort_keys=True, ensure_ascii=False) for row in expected]
    actual_lines = [json.dumps(row, sort_keys=True, ensure_ascii=False) for row in actual]
    difference = "\n".join(difflib.unified_diff(expected_lines, actual_lines, fromfile="source", tofile="rclone", lineterm=""))
    raise SystemExit(f"FAIL: {description}:\n{difference}")
file_count = sum(row.get("type") == "file" for row in expected)
directory_count = sum(row.get("type") == "directory" for row in expected)
manifest_count = sum(row.get("type") == "manifest" for row in expected)
print(f"ok: {description} ({file_count} files, {directory_count} directories, and {manifest_count} manifests match)")
PY
}

generate_source_manifest() {
  local output="$1"
  run_php '
    require "/var/www/html/lib/base.php";
    $root = \OCP\Server::get(\OCP\Files\IRootFolder::class);
    $entries = [];
    $walk = function ($folder, $prefix) use (&$walk, &$entries) {
      foreach ($folder->getDirectoryListing() as $node) {
        $path = $prefix . "/" . $node->getName();
        if ($node instanceof \OCP\Files\Folder) {
          $entries[] = ["path" => $path, "type" => "directory", "size" => 0, "sha256" => null];
          $walk($node, $path);
          continue;
        }
        if (!($node instanceof \OCP\Files\File)) {
          continue;
        }
        $stream = $node->fopen("r");
        if (!is_resource($stream)) {
          throw new \RuntimeException("Could not read source file");
        }
        $context = hash_init("sha256");
        $size = hash_update_stream($context, $stream);
        fclose($stream);
        $entries[] = ["path" => $path, "type" => "file", "size" => $size, "sha256" => hash_final($context)];
      }
    };
    $entries[] = ["path" => "files", "type" => "directory", "size" => 0, "sha256" => null];
    foreach (["testuser1", "testuser2", "testuser3"] as $uid) {
      $userFolder = $root->getUserFolder($uid);
      $entries[] = ["path" => "files/" . $uid, "type" => "directory", "size" => 0, "sha256" => null];
      $entries[] = ["path" => "files/" . $uid . "/data", "type" => "directory", "size" => 0, "sha256" => null];
      $walk($userFolder, "files/" . $uid . "/data");
    }
    usort($entries, static fn (array $a, array $b): int => strcmp($a["path"], $b["path"]));
    foreach ($entries as $entry) {
      echo json_encode($entry, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR), "\n";
    }
  ' > "$output"
}

manifest_file_stats() {
  python3 - "$1" "${2:-file}" <<'PY'
import json
import sys
from pathlib import Path

rows = [json.loads(line) for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if line]
selector = sys.argv[2]
if not rows:
    raise SystemExit("FAIL: source manifest is empty")
if any(row.get("type") not in {"file", "directory", "manifest"} for row in rows):
    raise SystemExit("FAIL: source manifest contains an unknown entry type")
selected = [row for row in rows if row["type"] in {"file", "manifest"}] if selector == "all" else [row for row in rows if row["type"] == selector]
if not selected:
    raise SystemExit(f"FAIL: source manifest contains no entries for selector {selector}")
print(sum(int(row["size"]) for row in selected), len(selected))
PY
}

assert_rclone_fixture_manifest() {
  python3 - "$1" <<'PY'
import json
import sys
from pathlib import Path

rows = {
    row["path"]: row
    for row in (
        json.loads(line)
        for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
        if line
    )
}
required = {
    "files/testuser1/data/empty-dir": "directory",
    "files/testuser1/data/empty-parent": "directory",
    "files/testuser1/data/empty-parent/empty-child": "directory",
    "files/testuser1/data/documents/unicode-äöü-😀.txt": "file",
    "files/testuser1/data/documents/reserved # % + ? = & ; , @.txt": "file",
}
for path, entry_type in required.items():
    row = rows.get(path)
    if row is None or row.get("type") != entry_type:
        raise SystemExit(f"FAIL: required {entry_type} fixture is missing from the source manifest: {path}")
print(f"ok: source manifest contains all {len(required)} explicit rclone fixtures")
PY
}

create_rclone_fixtures() {
  local user_base="http://localhost:${port}/remote.php/dav/files/testuser1"
  local auth='testuser1:testuser1-pass'
  local path code

  for path in empty-dir empty-parent empty-parent/empty-child; do
    code=$(curl -s --max-time 15 -u "$auth" -X MKCOL \
      -o /dev/null -w '%{http_code}' "$user_base/$path")
    assert_status 201 "$code" "create rclone fixture collection $path"
  done

  printf 'unicode fixture\n' > /tmp/regression-unicode-fixture.bin
  code=$(curl -s --max-time 15 -u "$auth" -X PUT \
    --data-binary @/tmp/regression-unicode-fixture.bin \
    -o /dev/null -w '%{http_code}' \
    "$user_base/documents/unicode-%C3%A4%C3%B6%C3%BC-%F0%9F%98%80.txt")
  assert_status 201 "$code" "create Unicode rclone fixture"

  printf 'reserved fixture\n' > /tmp/regression-reserved-fixture.bin
  code=$(curl -s --max-time 15 -u "$auth" -X PUT \
    --data-binary @/tmp/regression-reserved-fixture.bin \
    -o /dev/null -w '%{http_code}' \
    "$user_base/documents/reserved%20%23%20%25%20%2B%20%3F%20%3D%20%26%20%3B%20%2C%20%40.txt")
  assert_status 201 "$code" "create reserved-character rclone fixture"
}

assert_rclone_fixtures() {
  local path code
  for path in empty-dir empty-parent/empty-child; do
    code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 0' \
      -H 'Content-Type: application/xml; charset=utf-8' \
      --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><prop><displayname/></prop></propfind>' \
      -o /dev/null -w '%{http_code}' "$base/files/testuser1/data/$path/")
    assert_status 207 "$code" "backup exposes rclone fixture collection $path"
  done

  code=$(curl -s --max-time 15 -u "$handle:$password" \
    -o /tmp/regression-unicode-backup.bin -w '%{http_code}' \
    "$base/files/testuser1/data/documents/unicode-%C3%A4%C3%B6%C3%BC-%F0%9F%98%80.txt")
  assert_status 200 "$code" "backup exposes Unicode rclone fixture"
  assert_byte_identity /tmp/regression-unicode-fixture.bin /tmp/regression-unicode-backup.bin "Unicode fixture bytes"

  code=$(curl -s --max-time 15 -u "$handle:$password" \
    -o /tmp/regression-reserved-backup.bin -w '%{http_code}' \
    "$base/files/testuser1/data/documents/reserved%20%23%20%25%20%2B%20%3F%20%3D%20%26%20%3B%20%2C%20%40.txt")
  assert_status 200 "$code" "backup exposes reserved-character rclone fixture"
  assert_byte_identity /tmp/regression-reserved-fixture.bin /tmp/regression-reserved-backup.bin "reserved-character fixture bytes"
}

run_rclone_full_cycle() {
  local config=/tmp/regression-rclone.conf
  local destination=/tmp/regression-rclone-destination
  local negative_dest=/tmp/regression-rclone-negative
  local first_log=/tmp/regression-rclone-first.jsonl
  local second_log=/tmp/regression-rclone-second.jsonl
  local third_log=/tmp/regression-rclone-third.jsonl
  local source_manifest=/tmp/regression-rclone-source.jsonl
  local modified=/tmp/regression-rclone-modified.bin
  local manifest_stats expected_bytes expected_transfers modified_bytes code manifest_bytes manifest_transfers
  local user_base="http://localhost:${port}/remote.php/dav/files/testuser1"
  local rclone_flags=(
    --create-empty-src-dirs
    --use-json-log -v --stats=1s --stats-one-line
    --retries 1 --low-level-retries 1 --contimeout 15s --timeout 60s
  )
  local manifest_exclude_flags=(
    --exclude 'manifest.json'
    --exclude 'files/manifest.json'
    --exclude 'files/*/manifest.json'
  )

  if [[ "$encryption_mode" == "per-user" ]]; then
    fail "rclone full cycle requires readable unencrypted or master-key content"
  fi
  if ! command -v rclone >/dev/null 2>&1; then
    fail "rclone is required when RUN_RCLONE=1"
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    fail "python3 is required for rclone manifest and stats assertions"
  fi

  rm -rf "$destination" "$negative_dest"
  rm -f "$config" "$first_log" "$second_log" "$third_log" "$source_manifest" "$modified"
  install -m 600 /dev/null "$config"
  mkdir -p "$destination"
  trap 'rm -f /tmp/regression-rclone.conf /tmp/regression-rclone-first.jsonl /tmp/regression-rclone-second.jsonl /tmp/regression-rclone-third.jsonl /tmp/regression-rclone-source.jsonl /tmp/regression-rclone-modified.bin; rm -rf /tmp/regression-rclone-destination /tmp/regression-rclone-negative' EXIT

  rclone --config "$config" config create backup webdav \
    url "$base/" vendor owncloud user "$handle" pass "$password" \
    --obscure --no-output
  echo "ok: synthetic rclone remote configured without credential output"

  create_rclone_fixtures
  assert_rclone_fixtures
  generate_source_manifest "$source_manifest"
  assert_rclone_fixture_manifest "$source_manifest"
  assert_endpoint_manifests "$source_manifest"
  append_endpoint_manifest_entries "$source_manifest"
  sort_manifest_rows "$source_manifest"

  manifest_stats=$(manifest_file_stats "$source_manifest" all)
  read -r expected_bytes expected_transfers <<< "$manifest_stats"

  rclone --config "$config" copy backup: "$destination" "${rclone_flags[@]}" \
    2>&1 | tee "$first_log"
  assert_transfer_stats "$first_log" "$expected_bytes" "$expected_transfers" "initial rclone full pull"
  assert_rclone_manifest "$source_manifest" "$destination" "rclone full pull matches the source manifest"

  cp -a "$destination" "$negative_dest"
  printf 'negative control\n' > "$negative_dest/negative-control.txt"
  if (assert_rclone_manifest "$source_manifest" "$negative_dest" "negative control") >/dev/null 2>&1; then
    fail "rclone manifest negative control accepted an extra file"
  fi
  rm -rf "$negative_dest"
  cp -a "$destination" "$negative_dest"
  mkdir "$negative_dest/negative-empty-directory"
  if (assert_rclone_manifest "$source_manifest" "$negative_dest" "negative control") >/dev/null 2>&1; then
    fail "rclone manifest negative control accepted an extra empty directory"
  fi
  rm -rf "$negative_dest"
  cp -a "$destination" "$negative_dest"
  python3 - "$negative_dest/files/testuser1/manifest.json" <<'PY'
import json
import sys
from pathlib import Path
path = Path(sys.argv[1])
payload = json.loads(path.read_text(encoding="utf-8"))
payload["totalBytes"] = 999999999
path.write_text(json.dumps(payload), encoding="utf-8")
PY
  if (assert_rclone_manifest "$source_manifest" "$negative_dest" "negative control") >/dev/null 2>&1; then
    fail "rclone manifest negative control accepted an altered manifest hash"
  fi
  if (assert_transfer_stats "$first_log" 0 0 "negative control") >/dev/null 2>&1; then
    fail "rclone stats negative control accepted nonzero transfers"
  fi
  echo "ok: rclone negative controls reject extra files, empty directories, altered manifests, and nonzero transfer stats"
  rm -rf "$negative_dest"

  rclone --config "$config" copy backup: "$destination" "${rclone_flags[@]}" "${manifest_exclude_flags[@]}" \
    2>&1 | tee "$second_log"
  assert_transfer_stats "$second_log" 0 0 "unchanged second user-data rclone pull"
  assert_rclone_manifest "$source_manifest" "$destination" "unchanged second rclone pull preserves the complete manifest"
  record_measurement "rclone: initial full pull matched $expected_transfers objects ($expected_bytes bytes); unchanged second user-data pull excluded on-demand manifests and transferred 0 bytes"

  printf 'synthetic document 1 modified after the first pull\n' > "$modified"
  modified_bytes=$(wc -c < "$modified" | tr -d ' ')
  code=$(curl -s --max-time 15 -u 'testuser1:testuser1-pass' -X PUT \
    --data-binary @"$modified" -o /dev/null -w '%{http_code}' \
    "$user_base/documents/readme.txt")
  assert_status 204 "$code" "modify one source file through user WebDAV"
  generate_source_manifest "$source_manifest"
  assert_rclone_fixture_manifest "$source_manifest"
  assert_endpoint_manifests "$source_manifest"
  append_endpoint_manifest_entries "$source_manifest"
  sort_manifest_rows "$source_manifest"
  manifest_stats=$(manifest_file_stats "$source_manifest" manifest)
  read -r manifest_bytes manifest_transfers <<< "$manifest_stats"
  expected_bytes=$((modified_bytes + manifest_bytes))
  expected_transfers=$((1 + manifest_transfers))

  sleep 1.1
  rclone --config "$config" copy backup: "$destination" "${rclone_flags[@]}" \
    2>&1 | tee "$third_log"
  assert_transfer_stats "$third_log" "$expected_bytes" "$expected_transfers" "single-file modification and manifest refresh rclone pull"
  assert_byte_identity "$modified" "$destination/files/testuser1/data/documents/readme.txt" "modified file bytes after third pull"
  assert_rclone_manifest "$source_manifest" "$destination" "third rclone pull matches the regenerated complete manifest"
  record_measurement "rclone: modification pulled exactly 1 user file plus $manifest_transfers refreshed manifests ($expected_bytes bytes total); complete inventory matched again"

  rm -f "$config" "$first_log" "$second_log" "$third_log" "$source_manifest" "$modified"
  rm -rf "$destination" "$negative_dest"
}

run_large_file_checks() {
  local large_file_bytes="${NC_LARGE_FILE_BYTES:-}"
  local source=/tmp/regression-large-source.bin
  local download=/tmp/regression-large-download.bin
  local expected=/tmp/regression-large-expected-range.bin
  local actual=/tmp/regression-large-actual-range.bin
  local headers=/tmp/regression-large.headers
  local user_base="http://localhost:${port}/remote.php/dav/files/testuser1"
  local backup_file="$base/files/testuser1/data/large-file.bin"
  local code suffix_start

  if [[ -z "$large_file_bytes" ]]; then
    return
  fi
  if [[ ! "$large_file_bytes" =~ ^[0-9]+$ ]] || (( large_file_bytes < 2097152 )); then
    fail "NC_LARGE_FILE_BYTES must be an integer of at least 2097152 bytes"
  fi
  if [[ "$encryption_mode" == "per-user" ]]; then
    fail "large-file content checks require readable unencrypted or master-key content"
  fi

  head -c "$large_file_bytes" /dev/urandom > "$source"
  code=$(curl -s --max-time 120 -u 'testuser1:testuser1-pass' -X PUT \
    --data-binary @"$source" -o /dev/null -w '%{http_code}' "$user_base/large-file.bin")
  assert_status 201 "$code" "large-file fixture upload through user WebDAV"
  echo "ok: large-file fixture uploaded ($large_file_bytes bytes)"

  code=$(curl -s --max-time 120 -u "$handle:$password" \
    -D "$headers" -o "$download" -w '%{http_code}' "$backup_file")
  assert_status 200 "$code" "large-file streamed GET"
  assert_header "$headers" Content-Length "$large_file_bytes" "large-file GET length"
  assert_byte_identity "$source" "$download" "large-file streamed GET byte identity"

  code=$(curl -s --max-time 30 -u "$handle:$password" -I \
    -D "$headers" -o "$actual" -w '%{http_code}' "$backup_file")
  assert_status 200 "$code" "large-file HEAD"
  assert_header "$headers" Content-Length "$large_file_bytes" "large-file HEAD length"
  assert_head_has_no_body "$headers" "$actual" "large-file HEAD"

  dd if="$source" of="$expected" bs=1048576 skip=1 count=1 status=none
  code=$(curl -s --max-time 60 -u "$handle:$password" -H 'Range: bytes=1048576-2097151' \
    -D "$headers" -o "$actual" -w '%{http_code}' "$backup_file")
  assert_status 206 "$code" "large-file second-MiB Range"
  assert_header "$headers" Content-Range "bytes 1048576-2097151/$large_file_bytes" "large-file second-MiB Content-Range"
  assert_header "$headers" Content-Length '1048576' "large-file second-MiB length"
  assert_byte_identity "$expected" "$actual" "large-file second-MiB exact bytes"

  tail -c 1024 "$source" > "$expected"
  suffix_start=$((large_file_bytes - 1024))
  code=$(curl -s --max-time 60 -u "$handle:$password" -H 'Range: bytes=-1024' \
    -D "$headers" -o "$actual" -w '%{http_code}' "$backup_file")
  assert_status 206 "$code" "large-file suffix Range"
  assert_header "$headers" Content-Range "bytes $suffix_start-$((large_file_bytes - 1))/$large_file_bytes" "large-file suffix Content-Range"
  assert_header "$headers" Content-Length '1024' "large-file suffix length"
  assert_byte_identity "$expected" "$actual" "large-file suffix exact bytes"

  code=$(curl -s --max-time 30 -u "$handle:$password" -H "Range: bytes=$large_file_bytes-" \
    -o /dev/null -w '%{http_code}' "$backup_file")
  assert_no_server_error "$code" "large-file invalid Range"
  assert_status 416 "$code" "large-file invalid Range"
  record_measurement "large file: $large_file_bytes bytes streamed byte-identical (cmp); HEAD, second-MiB, suffix, and invalid Range checks passed"

  rm -f "$source" "$download" "$expected" "$actual" "$headers"
}

assert_home_set() {
  local expected="$1" response_file="$2" description="$3" prefix="${4:-}"
  local actual
  actual=$(grep -oE '<d:href>[^<]+</d:href>' "$response_file" \
    | sed -E 's|<d:href>/remote.php/webdavbackup/dav/??||; s|</d:href>||' \
    | sed -E "s|^${prefix}/??||" \
    | grep -E '^[^/]+/?$' \
    | sed 's|/$||' \
    | sort -u)
  if [[ "$actual" != "$expected" ]]; then
    fail "$description: expected [$(echo "$expected" | tr '\n' ' ')], got [$(echo "$actual" | tr '\n' ' ')]"
  fi
  echo "ok: $description (exact set match)"
}

download_endpoint_manifests() {
  local spec name path code
  for spec in \
    'global:manifest.json' \
    'app:files/manifest.json' \
    'user1:files/testuser1/manifest.json' \
    'user2:files/testuser2/manifest.json' \
    'user3:files/testuser3/manifest.json'; do
    name="${spec%%:*}"
    path="${spec#*:}"
    code=$(curl -s --max-time 120 -u "$handle:$password" \
      -D "/tmp/regression-manifest-$name.headers" \
      -o "/tmp/regression-manifest-$name.json" -w '%{http_code}' "$base/$path")
    assert_no_server_error "$code" "manifest GET $path"
    assert_status 200 "$code" "manifest GET $path"
    assert_header "/tmp/regression-manifest-$name.headers" Content-Type 'application/json' "manifest GET $path content type"
  done
}

validate_endpoint_manifests() {
  python3 - "$1" <<'PY'
import datetime
import json
import sys
from pathlib import Path

source_path = Path(sys.argv[1])
source = [json.loads(line) for line in source_path.read_text(encoding="utf-8").splitlines() if line]


def require(condition, message):
    if not condition:
        raise SystemExit(f"FAIL: manifest validation: {message}")


def load(name):
    path = Path(f"/tmp/regression-manifest-{name}.json")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SystemExit(f"FAIL: manifest validation: cannot load {name}: {error}") from error
    require(isinstance(payload, dict), f"{name} is not a JSON object")
    require(set(payload) >= {"version", "generated"}, f"{name} lacks version/generated")
    require(payload["version"] == 2, f"{name} has unsupported version")
    try:
        datetime.datetime.strptime(payload["generated"], "%Y-%m-%dT%H:%M:%SZ")
    except (KeyError, TypeError, ValueError) as error:
        raise SystemExit(f"FAIL: manifest validation: {name} has invalid generated timestamp") from error
    return payload


global_payload = load("global")
require(set(global_payload) == {"version", "generated", "apps", "appCount"}, "global manifest schema mismatch")
require(global_payload["apps"] == ["files"], "global manifest app list mismatch")
require(global_payload["appCount"] == 1, "global manifest app count mismatch")

app_payload = load("app")
require(
    set(app_payload) == {"version", "generated", "app", "users", "totalBytes"},
    "app manifest schema mismatch",
)
require(app_payload["app"] == "files", "app manifest app ID mismatch")
require(app_payload["users"] == ["testuser1", "testuser2", "testuser3"], "app manifest user list mismatch")
source_files = [row for row in source if row.get("type") == "file"]
require(app_payload["totalBytes"] == sum(int(row["size"]) for row in source_files), "app manifest totalBytes mismatch")

for index, uid in enumerate(("testuser1", "testuser2", "testuser3"), start=1):
    payload = load(f"user{index}")
    require(set(payload) == {"version", "generated", "user", "totalBytes", "lastModified"}, f"{uid} manifest schema mismatch")
    require(payload["user"] == uid, f"{uid} manifest user mismatch")
    prefix = f"files/{uid}/"
    expected_bytes = sum(
        int(row["size"])
        for row in source_files
        if row["path"].startswith(prefix)
    )
    require(payload["totalBytes"] == expected_bytes, f"{uid} totalBytes mismatch")
    require(type(payload["lastModified"]) is int and payload["lastModified"] > 0, f"{uid} has invalid lastModified")

print(f"ok: global/app/user manifests (v2) match source: totalBytes across {len(source_files)} files")
PY
}

assert_endpoint_manifests() {
  download_endpoint_manifests
  validate_endpoint_manifests "$1"
}

append_endpoint_manifest_entries() {
  python3 - "$1" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

output = Path(sys.argv[1])
specs = [
    ("manifest.json", "global"),
    ("files/manifest.json", "app"),
    ("files/testuser1/manifest.json", "user1"),
    ("files/testuser2/manifest.json", "user2"),
    ("files/testuser3/manifest.json", "user3"),
]
with output.open("a", encoding="utf-8") as stream:
    for path, name in specs:
        manifest_path = Path(f"/tmp/regression-manifest-{name}.json")
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        payload.pop("generated", None)
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        row = {
            "path": path,
            "type": "manifest",
            "size": manifest_path.stat().st_size,
            "sha256": hashlib.sha256(canonical).hexdigest(),
        }
        stream.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
PY
}

sort_manifest_rows() {
  python3 - "$1" <<'PY'
import json
import sys
from pathlib import Path
path = Path(sys.argv[1])
rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
rows.sort(key=lambda row: row["path"])
temporary = path.with_name(path.name + ".sorted")
temporary.write_text("".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
temporary.replace(path)
PY
}

assert_manifest_read_methods() {
  local spec name path expected_size code
  for spec in \
    'global:manifest.json' \
    'app:files/manifest.json' \
    'user1:files/testuser1/manifest.json' \
    'user2:files/testuser2/manifest.json' \
    'user3:files/testuser3/manifest.json'; do
    name="${spec%%:*}"
    path="${spec#*:}"
    expected_size=$(wc -c < "/tmp/regression-manifest-$name.json" | tr -d ' ')
    code=$(curl -s --max-time 120 -u "$handle:$password" -I \
      -D "/tmp/regression-manifest-$name-head.headers" \
      -o "/tmp/regression-manifest-$name-head.bin" -w '%{http_code}' "$base/$path")
    assert_status 200 "$code" "manifest HEAD $path"
    assert_header "/tmp/regression-manifest-$name-head.headers" Content-Length "$expected_size" "manifest HEAD $path length"
    assert_head_has_no_body "/tmp/regression-manifest-$name-head.headers" "/tmp/regression-manifest-$name-head.bin" "manifest HEAD $path"
    code=$(curl -s --max-time 120 -u "$handle:$password" -X PROPFIND -H 'Depth: 0' \
      -H 'Content-Type: application/xml; charset=utf-8' \
      --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><prop><displayname/></prop></propfind>' \
      -o "/tmp/regression-manifest-$name-propfind.xml" -w '%{http_code}' "$base/$path")
    assert_status 207 "$code" "manifest PROPFIND $path"
  done
}

assert_per_user_manifest_refusals() {
  local path code
  code=$(curl -s --max-time 30 -u "$handle:$password" \
    -o /tmp/regression-manifest-global.json -w '%{http_code}' "$base/manifest.json")
  assert_status 200 "$code" "global manifest remains readable in per-user mode"
  python3 - <<'PY'
import json
from pathlib import Path
payload = json.loads(Path("/tmp/regression-manifest-global.json").read_text(encoding="utf-8"))
assert set(payload) == {"version", "generated", "apps", "appCount"}
assert payload["version"] == 2 and payload["apps"] == ["files"] and payload["appCount"] == 1
print("ok: global manifest schema is valid in per-user mode")
PY
  for path in \
    files/manifest.json \
    files/testuser1/manifest.json \
    files/testuser2/manifest.json \
    files/testuser3/manifest.json; do
    code=$(curl -s --max-time 120 -u "$handle:$password" \
      -D /tmp/regression-manifest-refused.headers \
      -o /tmp/regression-manifest-refused.bin -w '%{http_code}' "$base/$path")
    assert_no_server_error "$code" "per-user manifest refusal $path"
    assert_status 403 "$code" "per-user manifest refusal $path"
    assert_header /tmp/regression-manifest-refused.headers X-WebDAV-Backup-Status 'unsupported-encryption' "per-user manifest refusal $path"
    if grep -q 'totalBytes\|lastModified\|totalFiles\|sha256' /tmp/regression-manifest-refused.bin; then
      fail "per-user manifest refusal $path leaked inventory metadata"
    fi
  done
}

assert_app_manifest_users() {
  local expected="$1" code
  code=$(curl -s --max-time 120 -u "$handle:$password" \
    -o /tmp/regression-manifest-app-users.json -w '%{http_code}' "$base/files/manifest.json")
  assert_status 200 "$code" "app manifest user-list check"
  python3 - "$expected" <<'PY'
import json
import sys
from pathlib import Path
payload = json.loads(Path("/tmp/regression-manifest-app-users.json").read_text(encoding="utf-8"))
expected = sys.argv[1].split(",") if sys.argv[1] else []
assert payload["users"] == expected, (payload["users"], expected)
print(f"ok: app manifest users match {expected}")
PY
}

restart_nextcloud() {
  "${compose[@]}" restart nextcloud
  local ready=""
  for _ in $(seq 1 30); do
    if curl -s --max-time 5 -o /dev/null "http://localhost:${port}/status.php"; then
      ready=1
      break
    fi
    sleep 2
  done
  if [[ -z "$ready" ]]; then
    fail "Nextcloud did not return after restart"
  fi
  container="$("${compose[@]}" ps -q nextcloud)"
  echo "ok: container restarted ($container)"
}

run_negative_controls() {
  printf 'expected bytes\n' > /tmp/regression-negative-expected.bin
  printf 'altered bytes\n' > /tmp/regression-negative-actual.bin
  if (assert_byte_identity /tmp/regression-negative-expected.bin /tmp/regression-negative-actual.bin 'negative control') >/dev/null 2>&1; then
    fail "negative control accepted altered bytes"
  fi
  if (assert_status 200 201 'negative control') >/dev/null 2>&1; then
    fail "negative control accepted a wrong status"
  fi
  cat > /tmp/regression-negative-homes.xml <<'XML'
<d:multistatus xmlns:d="DAV:">
  <d:response><d:href>/remote.php/webdavbackup/dav/files/</d:href></d:response>
  <d:response><d:href>/remote.php/webdavbackup/dav/extra/</d:href></d:response>
</d:multistatus>
XML
  if (assert_home_set 'files' /tmp/regression-negative-homes.xml 'negative control') >/dev/null 2>&1; then
    fail "negative control accepted an extra app"
  fi
  printf 'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n' > /tmp/regression-negative-head-headers
  cp /tmp/regression-negative-head-headers /tmp/regression-negative-head-output
  printf 'unexpected body' >> /tmp/regression-negative-head-output
  if (assert_head_has_no_body /tmp/regression-negative-head-headers /tmp/regression-negative-head-output 'negative control') >/dev/null 2>&1; then
    fail "negative control accepted a HEAD response body"
  fi
  echo "ok: negative controls reject altered bytes, wrong statuses, extra apps, and HEAD bodies"
}

run_negative_controls

echo "=== Resolving container ==="
container="$("${compose[@]}" ps -q nextcloud)"
if [[ -z "$container" ]]; then
  fail "no nextcloud container found in compose project '$project' (file: $file)"
fi
echo "ok: container $container"

echo "=== Installing app from checkout ==="
"$repo_root/build/test-instance/install-app.sh" --container "$container" "$repo_root" webdavbackup
run_occ app:enable webdavbackup

echo "=== Verifying automatic service registration ==="
remote_value="$(run_occ config:app:get core remote_webdavbackup)"
if [[ "$remote_value" != "webdavbackup/appinfo/v1/dav.php" ]]; then
  fail "core::remote_webdavbackup: expected 'webdavbackup/appinfo/v1/dav.php', got '$remote_value'"
fi
echo "ok: core::remote_webdavbackup = $remote_value"

echo "=== Restarting container to clear the remote service cache ==="
restart_nextcloud

echo "=== Unconfigured backup account fails closed ==="
# Tested before any config is set: the fast config cache persists across occ
# commands, so changing config mid-test would not take effect in subsequent
# HTTP requests.
code=$(curl -s --max-time 15 -u "$handle:$password" -o /dev/null -w '%{http_code}' "$base/")
assert_no_server_error "$code" "unconfigured backup account"
assert_status 401 "$code" "unconfigured backup account"

echo "=== Configuring synthetic backup account ==="
# Hash must be produced by the instance's own IHasher (the production code
# path), not by a raw PHP password_hash() call.
hash="$(run_php '
  require "/var/www/html/lib/base.php";
  $hasher = \OCP\Server::get(\OCP\Security\IHasher::class);
  echo $hasher->hash("regression-test-password");
')"
if [[ -z "$hash" ]]; then
  fail "IHasher did not produce a hash"
fi
set_app_config accounts "[{\"handle\":\"$handle\",\"passwordHash\":\"$hash\"}]"
set_app_config exposed_home_users '["testuser1","testuser2","testuser3"]'

# Restart the container to clear the fast config cache populated during the
# unconfigured test above. occ runs in a separate process and does not
# invalidate the web server's cache.
echo "=== Restarting container to clear config cache ==="
restart_nextcloud

echo "=== HTTP checks against $base ==="

code=$(curl -s --max-time 15 -o /dev/null -w '%{http_code}' "$base/")
assert_status 401 "$code" "missing credentials"

code=$(curl -s --max-time 15 -u "$handle:wrong-password" -o /dev/null -w '%{http_code}' "$base/")
assert_status 401 "$code" "wrong credentials"

www_auth=$(curl -s --max-time 15 -D - -o /dev/null "$base/" | grep -i '^WWW-Authenticate:' || true)
if [[ "$www_auth" != *'Basic'* ]]; then
  fail "401 response missing WWW-Authenticate: Basic header (got: $www_auth)"
fi
echo "ok: 401 carries WWW-Authenticate: Basic"

code=$(curl -s --max-time 15 -X OPTIONS -o /dev/null -w '%{http_code}' "$base/")
assert_status 401 "$code" "OPTIONS without credentials"
code=$(curl -s --max-time 15 -u "$handle:$password" -X OPTIONS \
  -D /tmp/regression-options.headers -o /tmp/regression-options.bin -w '%{http_code}' "$base/")
assert_status 200 "$code" "OPTIONS with valid credentials"
assert_header /tmp/regression-options.headers Allow 'OPTIONS, GET, HEAD, PROPFIND' "OPTIONS read-only methods"
assert_header /tmp/regression-options.headers DAV '1' "OPTIONS DAV level"
assert_header /tmp/regression-options.headers MS-Author-Via 'DAV' "OPTIONS authoring header"
assert_header /tmp/regression-options.headers Accept-Ranges 'bytes' "OPTIONS range support"
assert_header /tmp/regression-options.headers Content-Length '0' "OPTIONS empty response"
if [[ -s /tmp/regression-options.bin ]]; then
  fail "OPTIONS returned a response body"
fi

code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><prop><displayname/></prop></propfind>' \
  -o /tmp/regression-propfind.xml -w '%{http_code}' "$base/")
assert_status 207 "$code" "valid PROPFIND"
assert_no_server_error "$code" "valid PROPFIND"

expected_root=$(printf 'files\nmanifest.json')
assert_home_set "$expected_root" /tmp/regression-propfind.xml "PROPFIND root lists exactly the files app and global manifest"

expected_homes=$(printf 'manifest.json\ntestuser1\ntestuser2\ntestuser3')
code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><prop><displayname/></prop></propfind>' \
  -o /tmp/regression-files-propfind.xml -w '%{http_code}' "$base/files/")
assert_status 207 "$code" "files app PROPFIND"
assert_home_set "$expected_homes" /tmp/regression-files-propfind.xml "files app lists exactly the configured homes and app manifest" 'files'

code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><prop><displayname/></prop></propfind>' \
  -o /tmp/regression-user-propfind.xml -w '%{http_code}' "$base/files/testuser1/")
assert_status 207 "$code" "user home PROPFIND"
expected_user_children=$(printf 'data\nmanifest.json')
assert_home_set "$expected_user_children" /tmp/regression-user-propfind.xml "user home lists exactly data and the user manifest" 'files/testuser1'

code=$(curl -s --max-time 15 -u "$handle:$password" \
  -o /tmp/regression-old-path.bin -w '%{http_code}' "$base/testuser1/documents/readme.txt")
assert_no_server_error "$code" "old user-centric path"
assert_status 404 "$code" "old user-centric path exposes no content"
if grep -q 'synthetic document' /tmp/regression-old-path.bin; then
  fail "old user-centric path returned file content"
fi

echo "=== Reserved service-root paths (issue #84) ==="
# Everything below /remote.php/webdavbackup/ without the /dav/ prefix is
# reserved for future non-DAV endpoints and returns 404 without exposing
# data, even with valid credentials (ADR-0010). The router placeholder fails
# closed before authentication.
for path in '' 'files/' 'files/testuser1/data/documents/readme.txt' 'manifest.json' 'testuser1/documents/readme.txt' 'status.php' 'davious/'; do
  code=$(curl -s --max-time 15 -u "$handle:$password" \
    -o /tmp/regression-reserved.bin -w '%{http_code}' "$service_base/$path")
  assert_no_server_error "$code" "reserved service-root path /$path"
  assert_status 404 "$code" "reserved service-root path /$path exposes no data"
  if grep -q 'synthetic document' /tmp/regression-reserved.bin; then
    fail "reserved service-root path /$path returned file content"
  fi
done

code=$(curl -s --max-time 15 -u "$handle:$password" \
  -o /dev/null -w '%{http_code}' "$service_base")
assert_no_server_error "$code" "service root without trailing slash"
assert_status 404 "$code" "service root without trailing slash is reserved"

code=$(curl -s --max-time 15 \
  -o /dev/null -w '%{http_code}' "$service_base/files/")
assert_no_server_error "$code" "unprefixed path without credentials"
assert_status 404 "$code" "unprefixed path without credentials exposes no data"

code=$(curl -s --max-time 15 -u "$handle:$password" -X PUT \
  --data-binary 'x' -o /dev/null -w '%{http_code}' \
  "$service_base/files/testuser1/data/documents/readme.txt")
assert_no_server_error "$code" "write to unprefixed path"
assert_status 404 "$code" "write to unprefixed path is refused with 404"

code=$(curl --path-as-is -s --max-time 15 -u "$handle:$password" \
  -o /dev/null -w '%{http_code}' "$service_base/%2e%2e/outside.txt")
assert_no_server_error "$code" "unprefixed encoded traversal"
assert_status 404 "$code" "unprefixed encoded traversal exposes no resource"

echo "=== Manifest checks ==="
if [[ "$encryption_mode" == "per-user" ]]; then
  assert_per_user_manifest_refusals
else
  manifest_source=/tmp/regression-endpoint-source.jsonl
  generate_source_manifest "$manifest_source"
  assert_endpoint_manifests "$manifest_source"
  assert_manifest_read_methods
  cp /tmp/regression-manifest-user1.json /tmp/regression-manifest-user1.backup
  python3 - <<'PY'
import json
from pathlib import Path
path = Path("/tmp/regression-manifest-user1.json")
payload = json.loads(path.read_text(encoding="utf-8"))
payload["totalBytes"] = 999999999
path.write_text(json.dumps(payload), encoding="utf-8")
PY
  if (validate_endpoint_manifests "$manifest_source") >/dev/null 2>&1; then
    fail "manifest negative control accepted an altered totalBytes"
  fi
  mv /tmp/regression-manifest-user1.backup /tmp/regression-manifest-user1.json
  cp /tmp/regression-manifest-global.json /tmp/regression-manifest-global.backup
  python3 - <<'PY'
import json
from pathlib import Path
path = Path("/tmp/regression-manifest-global.json")
payload = json.loads(path.read_text(encoding="utf-8"))
payload["apps"].append("dav")
payload["appCount"] = 2
path.write_text(json.dumps(payload), encoding="utf-8")
PY
  if (validate_endpoint_manifests "$manifest_source") >/dev/null 2>&1; then
    fail "manifest negative control accepted an altered app list"
  fi
  mv /tmp/regression-manifest-global.backup /tmp/regression-manifest-global.json
  echo "ok: manifest negative controls reject altered hashes and app lists"
fi

echo "=== Encoded traversal checks ==="
traversal_paths=(
  '%2e%2e/outside.txt'
  '%2E%2E/outside.txt'
  '../files/testuser1/data/documents/readme.txt'
  'files%2ftestuser1%2f..%2f..%2foutside.txt'
  'files/testuser1/%252e%252e/outside.txt'
  'files/testuser1/..%5coutside.txt'
  'files/testuser1/data/documents/%2e%2e/%2e%2e/%2e%2e/%2e%2e/files/testuser2/data/documents/readme.txt'
)
for path in "${traversal_paths[@]}"; do
  code=$(curl --path-as-is -s --max-time 15 -u "$handle:$password" \
    -o /tmp/regression-traversal.bin -w '%{http_code}' "$base/$path")
  assert_no_server_error "$code" "encoded traversal $path"
  assert_status 404 "$code" "encoded traversal $path exposes no resource"
  if grep -q 'synthetic document' /tmp/regression-traversal.bin; then
    fail "encoded traversal $path returned file content"
  fi
done

echo "=== Content GET check ==="
printf 'synthetic document 1\n' > /tmp/regression-expected-get.bin
code=$(curl -s --max-time 15 -u "$handle:$password" \
  -D /tmp/regression-get.headers \
  -o /tmp/regression-get.bin -w '%{http_code}' "$base/files/testuser1/data/documents/readme.txt")
assert_no_server_error "$code" "nested GET"
if [[ "$encryption_mode" == "per-user" ]]; then
  assert_status 403 "$code" "per-user encrypted GET is refused"
  if ! grep -qi '^X-WebDAV-Backup-Status:[[:space:]]*unsupported-encryption' /tmp/regression-get.headers; then
    fail "per-user encrypted GET is missing the unsupported-encryption header"
  fi
  if cmp -s /tmp/regression-expected-get.bin /tmp/regression-get.bin; then
    fail "per-user encrypted GET returned plaintext instead of the expected refusal"
  fi
  record_measurement "SSE: per-user mode; encrypted content refused with 403 (follow-up #41)"
else
  assert_status 200 "$code" "nested GET status"
  assert_byte_identity /tmp/regression-expected-get.bin /tmp/regression-get.bin "nested GET is byte-identical"
  record_measurement "SSE: $encryption_mode mode; backup GET byte identity passed"
fi

code=$(curl -s --max-time 15 -u "$handle:$password" -I \
  -D /tmp/regression-head.headers -o /tmp/regression-head.bin -w '%{http_code}' "$base/files/testuser1/data/documents/readme.txt")
if [[ "$encryption_mode" == "per-user" ]]; then
  assert_status 403 "$code" "per-user encrypted HEAD metadata is refused"
  assert_header /tmp/regression-head.headers X-WebDAV-Backup-Status 'unsupported-encryption' "per-user HEAD status header"
  if grep -qi '^Content-Length:[[:space:]]*21' /tmp/regression-head.headers; then
    fail "per-user encrypted HEAD disclosed the file size"
  fi
else
  assert_status 200 "$code" "HEAD metadata"
  assert_header /tmp/regression-head.headers Content-Length '21' "HEAD content length"
  assert_head_has_no_body /tmp/regression-head.headers /tmp/regression-head.bin "HEAD response"
fi

if [[ "$encryption_mode" == "per-user" ]]; then
  cat > /tmp/regression-metadata-request.xml <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<d:propfind xmlns:d="DAV:">
  <d:prop><d:getcontentlength/><d:getetag/><d:getcontenttype/><d:getlastmodified/></d:prop>
</d:propfind>
XML
  code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 0' \
    -H 'Content-Type: application/xml; charset=utf-8' \
    --data-binary @/tmp/regression-metadata-request.xml \
    -D /tmp/regression-metadata.headers -o /tmp/regression-metadata-response.xml -w '%{http_code}' \
    "$base/files/testuser1/data/documents/readme.txt")
  assert_no_server_error "$code" "per-user encrypted metadata PROPFIND"
  assert_status 403 "$code" "per-user encrypted metadata PROPFIND is refused"
  assert_header /tmp/regression-metadata.headers X-WebDAV-Backup-Status 'unsupported-encryption' "per-user metadata status header"
  if grep -qi 'getcontentlength\|getetag\|getcontenttype\|getlastmodified' /tmp/regression-metadata-response.xml; then
    fail "per-user encrypted metadata PROPFIND disclosed protected properties"
  fi
fi

code=$(curl -s --max-time 15 -u "$handle:$password" -H 'Range: bytes=0-4' \
  -D /tmp/regression-range.headers -o /tmp/regression-range.bin -w '%{http_code}' "$base/files/testuser1/data/documents/readme.txt")
if [[ "$encryption_mode" == "per-user" ]]; then
  assert_status 403 "$code" "per-user encrypted Range is refused"
  assert_header /tmp/regression-range.headers X-WebDAV-Backup-Status 'unsupported-encryption' "per-user Range status header"
else
  assert_status 206 "$code" "partial Range GET"
  assert_header /tmp/regression-range.headers Content-Range 'bytes 0-4/21' "Range content range"
  assert_header /tmp/regression-range.headers Content-Length '5' "Range content length"
  printf 'synth' > /tmp/regression-expected-range.bin
  assert_byte_identity /tmp/regression-expected-range.bin /tmp/regression-range.bin "Range returns exact partial bytes"
fi

code=$(curl -s --max-time 15 -u "$handle:$password" -H 'Range: bytes=99-100' \
  -o /dev/null -w '%{http_code}' "$base/files/testuser1/data/documents/readme.txt")
if [[ "$encryption_mode" == "per-user" ]]; then
  assert_status 403 "$code" "per-user encrypted invalid Range is refused"
else
  assert_status 416 "$code" "invalid Range is rejected"
fi

for method in PUT DELETE MKCOL PROPPATCH COPY MOVE LOCK UNLOCK; do
  headers=()
  data=()
  case "$method" in
    PUT)
      data=(--data-binary 'x')
      ;;
    PROPPATCH)
      data=(--data-binary '<?xml version="1.0" encoding="UTF-8"?><propertyupdate xmlns="DAV:"/>')
      ;;
    COPY|MOVE)
      headers=(-H "Destination: $base/files/testuser1/data/copy-target.txt")
      ;;
    LOCK)
      data=(--data-binary '<?xml version="1.0" encoding="UTF-8"?><lockinfo xmlns="DAV:"/>')
      ;;
    UNLOCK)
      headers=(-H 'Lock-Token: <urn:uuid:00000000-0000-0000-0000-000000000000>')
      ;;
  esac
  code=$(curl -s --max-time 15 -u "$handle:$password" -X "$method" \
    "${headers[@]}" "${data[@]}" \
    -o /dev/null -w '%{http_code}' "$base/files/testuser1/data/documents/readme.txt")
  assert_no_server_error "$code" "$method read-only refusal"
  assert_status 403 "$code" "$method is read-only refused"
done

for path in manifest.json files/manifest.json files/testuser1/manifest.json; do
  for method in PUT DELETE MKCOL PROPPATCH COPY MOVE LOCK UNLOCK; do
    code=$(curl -s --max-time 30 -u "$handle:$password" -X "$method" \
      -o /dev/null -w '%{http_code}' "$base/$path")
    assert_no_server_error "$code" "$method manifest read-only refusal $path"
    assert_status 403 "$code" "$method manifest read-only refusal $path"
  done
done

if [[ "${RUN_RCLONE:-0}" == "1" ]]; then
  echo "=== rclone full cycle ==="
  run_rclone_full_cycle
fi

if [[ -n "${NC_LARGE_FILE_BYTES:-}" ]]; then
  echo "=== Large-file streaming ==="
  run_large_file_checks
fi

echo "=== Edge cases ==="

# Direct entry point call. With credentials, Nextcloud core's login handling
# intercepts the request before the file executes (same root cause as #23)
# and returns 401. Without credentials, the entry point guard (or core
# routing) returns 404. Both are fail closed; neither may be 5xx.
code=$(curl -s --max-time 15 -u "$handle:$password" \
  -o /dev/null -w '%{http_code}' "http://localhost:${port}/apps/webdavbackup/appinfo/v1/dav.php")
assert_no_server_error "$code" "direct entry point call (with credentials)"
assert_status 401 "$code" "direct entry point with credentials (core intercepts)"

code=$(curl -s --max-time 15 \
  -o /dev/null -w '%{http_code}' "http://localhost:${port}/apps/webdavbackup/appinfo/v1/dav.php")
assert_no_server_error "$code" "direct entry point call (no credentials)"
assert_status 404 "$code" "direct entry point without credentials (guard/404)"

# Old app-route URL, both documented variants: must return 404, never 5xx.
for old_url in "$old_base_index/" "$old_base_pretty"; do
  code=$(curl -s --max-time 15 -o /dev/null -w '%{http_code}' "$old_url")
  assert_no_server_error "$code" "old app-route URL $old_url"
  assert_status 404 "$code" "old app-route URL $old_url exposes no data"
done

echo "=== Spike measurements ==="
owner_uid=$(run_php '
  require "/var/www/html/lib/base.php";
  $root = \OCP\Server::get(\OCP\Files\IRootFolder::class);
  $file = $root->getUserFolder("testuser1")->get("documents/readme.txt");
  $owner = $file->getOwner();
  echo $owner === null ? "" : $owner->getUID();
')
if [[ "$owner_uid" != "testuser1" ]]; then
  fail "owner measurement: expected testuser1, got '$owner_uid'"
fi
record_measurement "owner: source file remains owned by testuser1 after the backup GET"

cat > /tmp/regression-owner-request.xml <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns">
  <d:prop><oc:owner-id/><oc:owner-display-name/></d:prop>
</d:propfind>
XML
code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 0' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary @/tmp/regression-owner-request.xml \
  -o /tmp/regression-owner-response.xml -w '%{http_code}' \
  "$base/files/testuser1/data/documents/readme.txt")
assert_no_server_error "$code" "owner property PROPFIND"
assert_status 207 "$code" "owner property PROPFIND"
if grep -q 'owner-id' /tmp/regression-owner-response.xml; then
  owner_property="present"
else
  owner_property="absent"
fi
record_measurement "owner: DAV owner-id property is $owner_property"
record_measurement "DynDNS: not applicable; the phase 1 spike has no DynDNS or IP-pinning configuration"

echo "=== Trashbin and version exclusion ==="
user_base="http://localhost:${port}/remote.php/dav/files/testuser2"
printf 'synthetic document 2 updated\n' > /tmp/regression-updated-document.bin
code=$(curl -s --max-time 15 -u 'testuser2:testuser2-pass' -X PUT \
  --data-binary @/tmp/regression-updated-document.bin \
  -o /dev/null -w '%{http_code}' "$user_base/documents/readme.txt")
assert_status 204 "$code" "synthetic user update creates a version"
code=$(curl -s --max-time 15 -u 'testuser2:testuser2-pass' -X DELETE \
  -o /dev/null -w '%{http_code}' "$user_base/documents/readme.txt")
assert_status 204 "$code" "synthetic user moves the file to trash"
code=$(curl -s --max-time 15 -u "$handle:$password" \
  -o /dev/null -w '%{http_code}' "$base/files/testuser2/data/documents/readme.txt")
assert_no_server_error "$code" "deleted file GET"
assert_status 404 "$code" "deleted file is not exposed"

code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><prop><displayname/></prop></propfind>' \
  -o /tmp/regression-trash-propfind.xml -w '%{http_code}' "$base/files/testuser2/data/documents/")
assert_no_server_error "$code" "trash exclusion PROPFIND"
assert_status 207 "$code" "trash exclusion PROPFIND"
if grep -q 'readme.txt' /tmp/regression-trash-propfind.xml; then
  fail "deleted file remains visible in the documents collection"
fi
for path in files_trashbin files_versions; do
  code=$(curl -s --max-time 15 -u "$handle:$password" \
    -o /dev/null -w '%{http_code}' "$base/files/testuser2/data/$path/")
  assert_no_server_error "$code" "$path exclusion"
  assert_status 404 "$code" "$path is not exposed"
done
record_measurement "trashbin: deleted content and trash/version paths are not exposed"

echo "=== Disabled home ==="
run_occ user:disable testuser3
restart_nextcloud
code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><prop><displayname/></prop></propfind>' \
  -o /tmp/regression-disabled-home-propfind.xml -w '%{http_code}' "$base/files/")
assert_no_server_error "$code" "disabled home PROPFIND"
assert_status 207 "$code" "disabled home PROPFIND"
expected_homes=$(printf 'manifest.json\ntestuser1\ntestuser2')
assert_home_set "$expected_homes" /tmp/regression-disabled-home-propfind.xml "disabled home is omitted" 'files'
code=$(curl -s --max-time 15 -u "$handle:$password" \
  -o /dev/null -w '%{http_code}' "$base/files/testuser3/data/documents/readme.txt")
assert_no_server_error "$code" "disabled home direct GET"
assert_status 404 "$code" "disabled home direct GET exposes no content"
code=$(curl -s --max-time 30 -u "$handle:$password" \
  -o /dev/null -w '%{http_code}' "$base/files/testuser3/manifest.json")
assert_no_server_error "$code" "disabled home manifest GET"
assert_status 404 "$code" "disabled home manifest GET exposes no inventory"
if [[ "$encryption_mode" != "per-user" ]]; then
  assert_app_manifest_users 'testuser1,testuser2'
fi
record_measurement "disabled home: user, direct file URL, and manifest are not exposed while disabled"
run_occ user:enable testuser3
restart_nextcloud

echo "=== Home skeleton after user deletion ==="
run_occ user:delete testuser3
restart_nextcloud
code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><prop><displayname/></prop></propfind>' \
  -o /tmp/regression-deleted-home-propfind.xml -w '%{http_code}' "$base/files/")
assert_no_server_error "$code" "deleted home PROPFIND"
assert_status 207 "$code" "deleted home PROPFIND"
expected_homes=$(printf 'manifest.json\ntestuser1\ntestuser2')
assert_home_set "$expected_homes" /tmp/regression-deleted-home-propfind.xml "deleted home is omitted" 'files'
code=$(curl -s --max-time 15 -u "$handle:$password" \
  -o /dev/null -w '%{http_code}' "$base/files/testuser3/data/documents/readme.txt")
assert_no_server_error "$code" "deleted home direct GET"
assert_status 404 "$code" "deleted home direct GET exposes no skeleton"
code=$(curl -s --max-time 30 -u "$handle:$password" \
  -o /dev/null -w '%{http_code}' "$base/files/testuser3/manifest.json")
assert_no_server_error "$code" "deleted home manifest GET"
assert_status 404 "$code" "deleted home manifest GET exposes no inventory"
if [[ "$encryption_mode" != "per-user" ]]; then
  assert_app_manifest_users 'testuser1,testuser2'
fi
record_measurement "deleted home: user, direct file URL, and manifest are not exposed after deletion"

echo "=== Case-insensitive name collisions fail closed (issue #96) ==="
# Negative control: a case-variant sibling (Documents vs documents) must make
# every PROPFIND at or below the colliding collection fail closed with HTTP 403
# and name both colliding DAV paths (ADR-0012). The fixture is created through
# the synthetic user's own WebDAV and removed again so later checks stay clean.
collision_user_base="http://localhost:${port}/remote.php/dav/files/testuser1"
collision_user_auth='testuser1:testuser1-pass'

code=$(curl -s --max-time 15 -u "$collision_user_auth" -X MKCOL \
  -o /dev/null -w '%{http_code}' "$collision_user_base/Documents")
if [[ "$code" != "201" && "$code" != "405" ]]; then
  fail "could not create the synthetic case-colliding collection (HTTP $code)"
fi

code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><prop><displayname/></prop></propfind>' \
  -o /tmp/regression-collision.xml -w '%{http_code}' "$base/files/testuser1/data/")
assert_no_server_error "$code" "case-colliding data PROPFIND"
assert_status 403 "$code" "case-colliding data PROPFIND fails closed"
if ! grep -q 'Case-insensitive name collision detected' /tmp/regression-collision.xml; then
  fail "case-colliding data PROPFIND did not return the collision error message"
fi
if ! grep -q 'files/testuser1/data/Documents/' /tmp/regression-collision.xml; then
  fail "case-colliding data PROPFIND did not name the first colliding path"
fi
if ! grep -q 'files/testuser1/data/documents/' /tmp/regression-collision.xml; then
  fail "case-colliding data PROPFIND did not name the second colliding path"
fi
record_measurement "case-insensitive collision: HTTP 403 naming both colliding DAV paths"

code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><prop><displayname/></prop></propfind>' \
  -o /dev/null -w '%{http_code}' "$base/files/testuser1/data/Documents/")
assert_no_server_error "$code" "case-colliding nested PROPFIND"
assert_status 403 "$code" "case-colliding nested PROPFIND fails closed"

code=$(curl -s --max-time 15 -u "$collision_user_auth" -X DELETE \
  -o /dev/null -w '%{http_code}' "$collision_user_base/Documents")
if [[ "$code" != "204" ]]; then
  fail "could not remove the synthetic case-colliding collection (HTTP $code)"
fi

code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><prop><displayname/></prop></propfind>' \
  -o /dev/null -w '%{http_code}' "$base/files/testuser1/data/")
assert_no_server_error "$code" "recovered data PROPFIND"
assert_status 207 "$code" "data PROPFIND recovers after collision removal"
record_measurement "case-insensitive collision: tree recovers after manual resolution"

echo "=== Invalid exposed-home configuration fails closed ==="
# This is the single intentional 5xx negative control. Every valid-config check
# above still forbids 5xx; invalid configuration must never become an empty or
# incomplete backup tree (ADR-0011).
set_app_config exposed_home_users '{invalid'
restart_nextcloud
code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><prop><displayname/></prop></propfind>' \
  -D /tmp/regression-invalid-config.headers \
  -o /tmp/regression-invalid-config.xml -w '%{http_code}' "$base/files/")
assert_status 500 "$code" "invalid exposed-home configuration"
assert_header /tmp/regression-invalid-config.headers Content-Type 'application/xml; charset=utf-8' "invalid exposed-home configuration content type"
if grep -q '<d:href>' /tmp/regression-invalid-config.xml; then
  fail "invalid exposed-home configuration returned backup entries"
fi
if ! grep -q 'Internal server error' /tmp/regression-invalid-config.xml; then
  fail "invalid exposed-home configuration did not return the sanitized error message"
fi
if grep -q 'malformed JSON\|{invalid' /tmp/regression-invalid-config.xml; then
  fail "invalid exposed-home configuration leaked parser details"
fi
record_measurement "invalid exposed-home configuration: HTTP 500 with sanitized DAV error and no backup entries"

echo ""
echo "All regression checks passed."
