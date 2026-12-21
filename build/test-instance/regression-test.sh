#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
# Real-HTTP regression and optional rclone full-cycle test (issues #15/#23).
# Runs against a fresh local test instance with synthetic data only.
#
# Verifies:
#   - app installs from the current checkout and enables via occ app:enable
#   - core::remote_webdavbackup is registered automatically from info.xml
#   - unconfigured backup account -> 401 (fail closed, tested before any
#     config is set because the fast config cache persists across occ calls)
#   - missing/wrong credentials -> 401 with WWW-Authenticate
#   - valid PROPFIND -> 207 listing exactly the configured homes (exact set)
#   - unencrypted/master-key GET -> 200 with byte-identical content (SHA-256)
#   - per-user encrypted GET -> 403 with unsupported-encryption header
#   - PUT/DELETE/MKCOL/PROPPATCH/COPY/MOVE/LOCK/UNLOCK -> 403
#   - RUN_RCLONE=1: complete full pull with source SHA-256 manifest and an
#     unchanged second pull with zero transferred bytes and zero transfers
#   - owner, SSE, deleted-home, and trash/version measurements
#   - direct entry point call -> 401 with credentials (core intercepts) /
#     404 without credentials (guard); fail closed, no 5xx
#   - old app-route URL (both variants) -> 404 (no data access, no 5xx)
#
# Usage: ./regression-test.sh [compose-project] [compose-file] [port] [mode]
#   compose-project: compose project name (default: test-instance, matching
#                    the directory name Compose uses when -p is omitted)
#   compose-file:    docker-compose.yml or docker-compose.nc35.yml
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
file="${2:-docker-compose.yml}"
port="${3:-8080}"
encryption_mode="${4:-master}"
repo_root="$(cd ../.. && pwd)"

compose=(docker compose -f "$file" -p "$project")
base="http://localhost:${port}/remote.php/webdavbackup"
old_base_index="http://localhost:${port}/index.php/apps/webdavbackup/dav"
old_base_pretty="http://localhost:${port}/apps/webdavbackup/dav/"
handle="regression-handle"
password="regression-test-password"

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

assert_byte_identity() {
  local expected_file="$1" actual_file="$2" description="$3"
  local expected_sha actual_sha
  expected_sha=$(sha256sum "$expected_file" | cut -d' ' -f1)
  actual_sha=$(sha256sum "$actual_file" | cut -d' ' -f1)
  if [[ "$expected_sha" != "$actual_sha" ]]; then
    fail "$description: expected sha256=$expected_sha, got sha256=$actual_sha"
  fi
  echo "ok: $description (sha256: $actual_sha)"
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
paths = sorted((path for path in root.rglob("*") if path.is_file()), key=lambda path: path.relative_to(root).as_posix())
actual = []
for path in paths:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    actual.append({
        "path": path.relative_to(root).as_posix(),
        "size": path.stat().st_size,
        "sha256": digest.hexdigest(),
    })
if actual != expected:
    expected_lines = [json.dumps(row, sort_keys=True, ensure_ascii=False) for row in expected]
    actual_lines = [json.dumps(row, sort_keys=True, ensure_ascii=False) for row in actual]
    difference = "\n".join(difflib.unified_diff(expected_lines, actual_lines, fromfile="source", tofile="rclone", lineterm=""))
    raise SystemExit(f"FAIL: {description}:\n{difference}")
print(f"ok: {description} ({len(expected)} files match path, size, and SHA-256)")
PY
}

run_rclone_full_cycle() {
  local config=/tmp/regression-rclone.conf
  local destination=/tmp/regression-rclone-destination
  local negative_dest=/tmp/regression-rclone-negative
  local first_log=/tmp/regression-rclone-first.jsonl
  local second_log=/tmp/regression-rclone-second.jsonl
  local source_manifest=/tmp/regression-rclone-source.jsonl
  local manifest_stats expected_bytes expected_transfers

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
  rm -f "$config" "$first_log" "$second_log" "$source_manifest"
  install -m 600 /dev/null "$config"
  mkdir -p "$destination"
  trap 'rm -f /tmp/regression-rclone.conf; rm -rf /tmp/regression-rclone-destination /tmp/regression-rclone-negative' EXIT

  rclone --config "$config" config create backup webdav \
    url "$base/" vendor nextcloud user "$handle" pass "$password" \
    --obscure --no-output
  echo "ok: synthetic rclone remote configured without credential output"

  run_php '
    require "/var/www/html/lib/base.php";
    $root = \OCP\Server::get(\OCP\Files\IRootFolder::class);
    $entries = [];
    $walk = function ($folder, $prefix) use (&$walk, &$entries) {
      foreach ($folder->getDirectoryListing() as $node) {
        $path = $prefix . "/" . $node->getName();
        if ($node instanceof \OCP\Files\Folder) {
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
        $entries[] = ["path" => $path, "size" => $size, "sha256" => hash_final($context)];
      }
    };
    foreach (["testuser1", "testuser2", "testuser3"] as $uid) {
      $walk($root->getUserFolder($uid), $uid);
    }
    usort($entries, static fn (array $a, array $b): int => strcmp($a["path"], $b["path"]));
    foreach ($entries as $entry) {
      echo json_encode($entry, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR), "\n";
    }
  ' > "$source_manifest"

  manifest_stats=$(python3 - "$source_manifest" <<'PY'
import json
import sys
from pathlib import Path

rows = [json.loads(line) for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if line]
if not rows:
    raise SystemExit("FAIL: source manifest is empty")
print(sum(int(row["size"]) for row in rows), len(rows))
PY
)
  read -r expected_bytes expected_transfers <<< "$manifest_stats"

  rclone --config "$config" copy backup: "$destination" \
    --use-json-log -v --stats=1s --stats-one-line \
    --retries 1 --low-level-retries 1 --contimeout 15s --timeout 60s \
    2>&1 | tee "$first_log"
  assert_transfer_stats "$first_log" "$expected_bytes" "$expected_transfers" "initial rclone full pull"
  assert_rclone_manifest "$source_manifest" "$destination" "rclone full pull matches the source manifest"

  cp -a "$destination" "$negative_dest"
  printf 'negative control\n' > "$negative_dest/negative-control.txt"
  if (assert_rclone_manifest "$source_manifest" "$negative_dest" "negative control") >/dev/null 2>&1; then
    fail "rclone manifest negative control accepted an extra file"
  fi
  if (assert_transfer_stats "$first_log" 0 0 "negative control") >/dev/null 2>&1; then
    fail "rclone stats negative control accepted nonzero transfers"
  fi
  echo "ok: rclone negative controls reject extra files and nonzero transfer stats"
  rm -rf "$negative_dest"

  rclone --config "$config" copy backup: "$destination" \
    --use-json-log -v --stats=1s --stats-one-line \
    --retries 1 --low-level-retries 1 --contimeout 15s --timeout 60s \
    2>&1 | tee "$second_log"
  assert_transfer_stats "$second_log" 0 0 "unchanged second rclone pull"
  record_measurement "rclone: full pull matched $expected_transfers files ($expected_bytes bytes) by SHA-256; unchanged second pull transferred 0 bytes"

  rm -f "$config" "$source_manifest"
  rm -rf "$destination" "$negative_dest"
}

assert_home_set() {
  local expected="$1" response_file="$2" description="$3"
  local actual
  actual=$(grep -oE '<d:href>[^<]+</d:href>' "$response_file" \
    | sed -E 's|<d:href>/remote.php/webdavbackup/??||; s|</d:href>||' \
    | grep -E '^[^/]+/?$' \
    | sed 's|/$||' \
    | sort -u)
  if [[ "$actual" != "$expected" ]]; then
    fail "$description: expected [$(echo "$expected" | tr '\n' ' ')], got [$(echo "$actual" | tr '\n' ' ')]"
  fi
  echo "ok: $description (exact set match)"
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
  <d:response><d:href>/remote.php/webdavbackup/testuser1/</d:href></d:response>
  <d:response><d:href>/remote.php/webdavbackup/testuser2/</d:href></d:response>
</d:multistatus>
XML
  if (assert_home_set 'testuser1' /tmp/regression-negative-homes.xml 'negative control') >/dev/null 2>&1; then
    fail "negative control accepted an extra home"
  fi
  echo "ok: negative controls reject altered bytes, wrong statuses, and extra homes"
}

run_negative_controls

echo "=== Resolving container ==="
container="$("${compose[@]}" ps -q nextcloud)"
if [[ -z "$container" ]]; then
  fail "no nextcloud container found in compose project '$project' (file: $file)"
fi
echo "ok: container $container"

echo "=== Installing app from checkout ==="
docker exec -u root "$container" mkdir -p /var/www/html/apps/webdavbackup
docker cp "$repo_root/appinfo" "$container:/var/www/html/apps/webdavbackup/"
docker cp "$repo_root/lib" "$container:/var/www/html/apps/webdavbackup/"
docker exec -u root "$container" chown -R www-data:www-data /var/www/html/apps/webdavbackup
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
set_app_config basic_auth_handle "$handle"
set_app_config basic_auth_password_hash "$hash"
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

code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><allprop/></propfind>' \
  -o /tmp/regression-propfind.xml -w '%{http_code}' "$base/")
assert_status 207 "$code" "valid PROPFIND"
assert_no_server_error "$code" "valid PROPFIND"

expected_homes=$(printf 'testuser1\ntestuser2\ntestuser3')
assert_home_set "$expected_homes" /tmp/regression-propfind.xml "PROPFIND lists exactly the configured homes"

echo "=== Content GET check ==="
printf 'synthetic document 1\n' > /tmp/regression-expected-get.bin
code=$(curl -s --max-time 15 -u "$handle:$password" \
  -D /tmp/regression-get.headers \
  -o /tmp/regression-get.bin -w '%{http_code}' "$base/testuser1/documents/readme.txt")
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
      headers=(-H "Destination: $base/testuser1/copy-target.txt")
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
    -o /dev/null -w '%{http_code}' "$base/testuser1/documents/readme.txt")
  assert_no_server_error "$code" "$method read-only refusal"
  assert_status 403 "$code" "$method is read-only refused"
done

if [[ "${RUN_RCLONE:-0}" == "1" ]]; then
  echo "=== rclone full cycle ==="
  run_rclone_full_cycle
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
  "$base/testuser1/documents/readme.txt")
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
  -o /dev/null -w '%{http_code}' "$base/testuser2/documents/readme.txt")
assert_no_server_error "$code" "deleted file GET"
assert_status 404 "$code" "deleted file is not exposed"

code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><allprop/></propfind>' \
  -o /tmp/regression-trash-propfind.xml -w '%{http_code}' "$base/testuser2/documents/")
assert_no_server_error "$code" "trash exclusion PROPFIND"
assert_status 207 "$code" "trash exclusion PROPFIND"
if grep -q 'readme.txt' /tmp/regression-trash-propfind.xml; then
  fail "deleted file remains visible in the documents collection"
fi
for path in files_trashbin files_versions; do
  code=$(curl -s --max-time 15 -u "$handle:$password" \
    -o /dev/null -w '%{http_code}' "$base/testuser2/$path/")
  assert_no_server_error "$code" "$path exclusion"
  assert_status 404 "$code" "$path is not exposed"
done
record_measurement "trashbin: deleted content and trash/version paths are not exposed"

echo "=== Home skeleton after user deletion ==="
run_occ user:delete testuser3
restart_nextcloud
code=$(curl -s --max-time 15 -u "$handle:$password" -X PROPFIND -H 'Depth: 1' \
  -H 'Content-Type: application/xml; charset=utf-8' \
  --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><allprop/></propfind>' \
  -o /tmp/regression-deleted-home-propfind.xml -w '%{http_code}' "$base/")
assert_no_server_error "$code" "deleted home PROPFIND"
assert_status 207 "$code" "deleted home PROPFIND"
expected_homes=$(printf 'testuser1\ntestuser2')
assert_home_set "$expected_homes" /tmp/regression-deleted-home-propfind.xml "deleted home is omitted"
code=$(curl -s --max-time 15 -u "$handle:$password" \
  -o /dev/null -w '%{http_code}' "$base/testuser3/documents/readme.txt")
assert_no_server_error "$code" "deleted home direct GET"
assert_status 404 "$code" "deleted home direct GET exposes no skeleton"
record_measurement "deleted home: user and direct file URL are not exposed after deletion"

echo ""
echo "All regression checks passed."
