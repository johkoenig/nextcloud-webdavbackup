#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
# Focused real-HTTP regression test for the DAV endpoint (issue #23).
# Runs against a fresh local test instance with synthetic data only.
#
# Verifies:
#   - app installs from the current checkout and enables via occ app:enable
#   - core::remote_webdavbackup is registered automatically from info.xml
#   - unconfigured backup account -> 401 (fail closed, tested before any
#     config is set because the fast config cache persists across occ calls)
#   - missing/wrong credentials -> 401 with WWW-Authenticate
#   - valid PROPFIND -> 207 listing exactly the configured homes (exact set)
#   - nested GET -> 200 with byte-identical content (SHA-256 comparison)
#   - PUT/DELETE -> 403 (read-only enforcement)
#   - direct entry point call -> 401 with credentials (core intercepts) /
#     404 without credentials (guard); fail closed, no 5xx
#   - old app-route URL (both variants) -> 404 (no data access, no 5xx)
#
# Usage: ./regression-test.sh [compose-project] [compose-file] [port]
#   compose-project: compose project name (default: test-instance, matching
#                    the directory name Compose uses when -p is omitted)
#   compose-file:    compose file (default: docker-compose.yml)
#   port:            host port of the instance (default: 8080)
#
# The container is resolved via 'docker compose ps -q nextcloud' so the
# script does not depend on the derived container name.
#
# Harness states:
#   NC 34: use the compose file from this repository (docker-compose.yml).
#   NC 35: requires the NC 35 compose file and parameterized setup from PR #18
#          (issue #15), which owns the test harness. Run NC 34 first, then
#          NC 35, and record the non-sensitive results on issue #23.
#
# The repo root is two levels up from this script (build/test-instance/).
set -euo pipefail
cd "$(dirname "$0")"

project="${1:-test-instance}"
file="${2:-docker-compose.yml}"
port="${3:-8080}"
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
hash="$(docker exec -u www-data "$container" php -r '
  require "/var/www/html/lib/base.php";
  $hasher = \OCP\Server::get(\OCP\Security\IHasher::class);
  echo $hasher->hash("regression-test-password");
')"
if [[ -z "$hash" ]]; then
  fail "IHasher did not produce a hash"
fi
run_occ config:app:set webdavbackup basic_auth_handle --value="$handle"
run_occ config:app:set webdavbackup basic_auth_password_hash --value="$hash"
run_occ config:app:set webdavbackup exposed_home_users --value='["testuser1","testuser2"]'

# Restart the container to clear the fast config cache populated during the
# unconfigured test above. occ runs in a separate process and does not
# invalidate the web server's cache.
echo "=== Restarting container to clear config cache ==="
"${compose[@]}" restart nextcloud
for _ in $(seq 1 30); do
  if curl -s --max-time 5 -o /dev/null "http://localhost:${port}/status.php"; then
    break
  fi
  sleep 2
done
container="$("${compose[@]}" ps -q nextcloud)"
echo "ok: container restarted ($container)"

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

# Compare the exact set of top-level collection hrefs, not just presence of
# individual names. Extract hrefs, strip the base path prefix, keep only
# top-level collections (no further slash after the name), sort, compare.
expected_homes=$(printf 'testuser1\ntestuser2\n')
actual_homes=$(grep -oE '<d:href>[^<]+</d:href>' /tmp/regression-propfind.xml \
  | sed -E 's|<d:href>/remote.php/webdavbackup/??||; s|</d:href>||' \
  | grep -E '^[^/]+/?$' \
  | sed 's|/$||' \
  | sort -u)
if [[ "$actual_homes" != "$expected_homes" ]]; then
  fail "PROPFIND home set mismatch: expected [$(echo "$expected_homes" | tr '\n' ' ')], got [$(echo "$actual_homes" | tr '\n' ' ')]"
fi
echo "ok: PROPFIND lists exactly the configured homes (exact set match)"

# Byte-identical GET: compare SHA-256 of the source file inside the container
# with the SHA-256 of the HTTP response body. Command substitution strips
# trailing newlines, so a plain string comparison cannot prove byte identity.
echo "=== Byte-identical GET check ==="
code=$(curl -s --max-time 15 -u "$handle:$password" \
  -o /tmp/regression-get.bin -w '%{http_code}' "$base/testuser1/documents/readme.txt")
assert_status 200 "$code" "nested GET status"
expected_sha=$(docker exec -u www-data "$container" sha256sum /var/www/html/data/testuser1/files/documents/readme.txt | cut -d' ' -f1)
actual_sha=$(sha256sum /tmp/regression-get.bin | cut -d' ' -f1)
if [[ "$expected_sha" != "$actual_sha" ]]; then
  fail "nested GET byte mismatch: source sha256=$expected_sha, http sha256=$actual_sha"
fi
echo "ok: nested GET is byte-identical (sha256: $actual_sha)"

code=$(curl -s --max-time 15 -u "$handle:$password" -X PUT --data-binary 'x' \
  -o /dev/null -w '%{http_code}' "$base/testuser1/new.txt")
assert_status 403 "$code" "PUT is read-only refused"

code=$(curl -s --max-time 15 -u "$handle:$password" -X DELETE \
  -o /dev/null -w '%{http_code}' "$base/testuser1/documents/readme.txt")
assert_status 403 "$code" "DELETE is read-only refused"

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

echo ""
echo "All regression checks passed."
