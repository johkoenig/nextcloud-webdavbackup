#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
# Creates synthetic test data on the local test instance. Synthetic data only.
set -euo pipefail
cd "$(dirname "$0")"

run_occ() {
  docker compose exec -T -u www-data nextcloud php occ "$@"
}

echo "Waiting for Nextcloud to come up..."
until docker compose exec -T -u www-data nextcloud php occ status 2>/dev/null | grep -q '"installed": true'; do
  sleep 2
done

echo "Enabling server-side encryption (master key)..."
run_occ encryption:enable

echo "Creating synthetic test users..."
for i in 1 2 3; do
  if ! run_occ user:info "testuser$i" >/dev/null 2>&1; then
    docker compose exec -T -u www-data -e "TESTUSER${i}_PASSWORD=testuser$i-pass" nextcloud php occ user:add --password-from-env "testuser$i"
  fi
done

echo "Creating synthetic files..."
for i in 1 2 3; do
  docker compose exec -T -u www-data nextcloud bash -c     "mkdir -p /var/www/html/data/testuser$i/files/documents && echo 'synthetic document $i' > /var/www/html/data/testuser$i/files/documents/readme.txt"
done
run_occ files:scan --all

echo "Done. Admin login: admin / admin. Test users: testuser1..3 / testuserN-pass."
