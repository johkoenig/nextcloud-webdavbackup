#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
# Creates synthetic test data on a local test instance. Synthetic data only.
# Installs the instance when needed and uses bounded waits with sanitized
# diagnostics. NC_ENCRYPTION_MODE selects master (default) or per-user keys.
#
# Usage: ./setup.sh [compose-project] [compose-file] [port]
set -euo pipefail
cd "$(dirname "$0")"

project="${1:-}"
file="${2:-docker-compose.yml}"
port="${3:-8080}"
encryption_mode="${NC_ENCRYPTION_MODE:-master}"

compose=(docker compose -f "$file")
if [[ -n "$project" ]]; then
  compose+=(-p "$project")
fi

run_occ() {
  "${compose[@]}" exec -T -u www-data nextcloud php occ "$@"
}

occ_status() {
  "${compose[@]}" exec -T -u www-data nextcloud php occ status 2>/dev/null || true
}

is_installed() {
  grep -qE 'installed"?:[[:space:]]*true' <<<"$(occ_status)"
}

fail() {
  echo "ERROR: $1" >&2
  echo "--- occ status ---" >&2
  occ_status >&2
  echo "--- sanitized nextcloud logs ---" >&2
  "${compose[@]}" logs --tail=20 nextcloud 2>&1 \
    | sed -E 's/(password|passwd|token|secret|key)="[^"]*"/\1="***"/gi' >&2 || true
  exit 1
}

if [[ "$encryption_mode" != "master" && "$encryption_mode" != "per-user" ]]; then
  fail "unsupported NC_ENCRYPTION_MODE: $encryption_mode"
fi

echo "Waiting for the Nextcloud container to come up..."
up=""
for _ in $(seq 1 60); do
  if "${compose[@]}" exec -T -u www-data nextcloud php -v >/dev/null 2>&1; then
    up=1
    break
  fi
  sleep 2
done
if [[ -z "$up" ]]; then
  fail "the Nextcloud container did not come up within 2 minutes"
fi

if ! is_installed; then
  echo "Waiting for the automatic installation (up to 3 minutes)..."
  for _ in $(seq 1 90); do
    if is_installed; then
      break
    fi
    sleep 2
  done
fi

if ! is_installed; then
  echo "Installing Nextcloud explicitly..."
  if ! run_occ maintenance:install \
    --database mysql \
    --database-host "${NC_DB_HOST:-db}" \
    --database-name "${NC_DB_NAME:-nextcloud}" \
    --database-user "${NC_DB_USER:-nextcloud}" \
    --database-pass "${NC_DB_PASS:-nextcloud}" \
    --admin-user "${NC_ADMIN_USER:-admin}" \
    --admin-pass "${NC_ADMIN_PASS:-admin}" >/dev/null; then
    fail "the explicit Nextcloud installation failed"
  fi
fi

if ! is_installed; then
  fail "Nextcloud is not installed"
fi

echo "Enabling server-side encryption ($encryption_mode keys)..."
run_occ app:enable encryption
run_occ encryption:set-default-module OC_DEFAULT_MODULE
run_occ encryption:enable
if [[ "$encryption_mode" == "master" ]]; then
  run_occ encryption:enable-master-key <<< 'y'
else
  run_occ encryption:disable-master-key <<< 'y'
fi

echo "Creating synthetic test users..."
for i in 1 2 3; do
  if ! run_occ user:info "testuser$i" >/dev/null 2>&1; then
    "${compose[@]}" exec -T -u www-data -e "OC_PASS=testuser$i-pass" \
      nextcloud php occ user:add --password-from-env "testuser$i"
  fi
done

if [[ "$encryption_mode" == "per-user" ]]; then
  echo "Initializing per-user keys and creating encrypted synthetic files..."
  for i in 1 2 3; do
    user_base="http://localhost:${port}/remote.php/dav/files/testuser$i"
    auth="testuser$i:testuser$i-pass"
    code=$(curl -s --max-time 20 -u "$auth" -X PROPFIND -H 'Depth: 0' \
      -H 'Content-Type: application/xml; charset=utf-8' \
      --data-binary '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><allprop/></propfind>' \
      -o /dev/null -w '%{http_code}' "$user_base/")
    if [[ "$code" != "207" ]]; then
      fail "could not initialize the synthetic user key (HTTP $code)"
    fi

    code=$(curl -s --max-time 20 -u "$auth" -X MKCOL \
      -o /dev/null -w '%{http_code}' "$user_base/documents")
    if [[ "$code" != "201" && "$code" != "405" ]]; then
      fail "could not create the synthetic documents collection (HTTP $code)"
    fi

    printf 'synthetic document %s\n' "$i" > "/tmp/webdavbackup-setup-$i.txt"
    code=$(curl -s --max-time 20 -u "$auth" -X PUT \
      --data-binary @"/tmp/webdavbackup-setup-$i.txt" \
      -o /dev/null -w '%{http_code}' "$user_base/documents/readme.txt")
    rm -f "/tmp/webdavbackup-setup-$i.txt"
    if [[ "$code" != "201" && "$code" != "204" ]]; then
      fail "could not create the encrypted synthetic document (HTTP $code)"
    fi
  done
else
  echo "Creating synthetic files..."
  for i in 1 2 3; do
    "${compose[@]}" exec -T -u www-data nextcloud bash -c \
      "mkdir -p /var/www/html/data/testuser$i/files/documents && printf 'synthetic document $i\n' > /var/www/html/data/testuser$i/files/documents/readme.txt"
  done
  run_occ files:scan --all
fi

echo "Synthetic test instance is ready."
