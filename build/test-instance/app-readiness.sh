#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# Bounded app-specific readiness probe for synthetic Nextcloud test instances.
# Usage: ./app-readiness.sh [base-url] [app-name]
set -euo pipefail

base_url="${1:-http://127.0.0.1:8080}"
app_name="${2:-webdavbackup}"
base_url="${base_url%/}"
attempts="${READINESS_ATTEMPTS:-60}"
interval="${READINESS_INTERVAL:-2}"

status_code() {
  curl -sS --max-time 5 -o /dev/null -w '%{http_code}' "$1" 2>/dev/null || true
}

ready=""
for _ in $(seq 1 "$attempts"); do
  core_status=$(status_code "$base_url/status.php")
  settings_status=$(status_code "$base_url/settings/admin/$app_name")
  asset_status=$(status_code "$base_url/apps/$app_name/js/webdavbackup-main.mjs")
  dav_status=$(status_code "$base_url/remote.php/$app_name/dav/")

  if [[ "$core_status" == "200" && "$asset_status" == "200" && "$dav_status" == "401" ]] && \
    [[ "$settings_status" == "200" || "$settings_status" == "302" || "$settings_status" == "401" || "$settings_status" == "403" ]]; then
    ready=1
    break
  fi
  sleep "$interval"
done

if [[ -z "$ready" ]]; then
  echo "App readiness failed: core=$core_status settings=$settings_status asset=$asset_status dav=$dav_status" >&2
  echo "Expected core=200, settings=200/302/401/403, asset=200, and unauthenticated DAV=401." >&2
  exit 1
fi

echo "ok: app readiness core=$core_status settings=$settings_status asset=$asset_status dav=$dav_status"
