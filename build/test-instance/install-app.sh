#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
# Install the exact app checkout, including runner-built frontend assets, and
# verify that the installed copies have the same SHA-256 hashes as the source.
# Synthetic test infrastructure only; no credentials or personal data.
#
# Usage:
#   ./install-app.sh --container <container-id> <app-source-dir> [app-name]
#   ./install-app.sh --destination <directory> <app-source-dir> [app-name]
#   ./install-app.sh --verify --container <container-id> <app-source-dir> [app-name]
#   ./install-app.sh --verify --destination <directory> <app-source-dir> [app-name]
set -euo pipefail

if [[ "${1:-}" == "--self-test" ]]; then
  self_test_dir=$(mktemp -d)
  trap 'rm -rf "$self_test_dir"' EXIT
  self_test_source="$self_test_dir/source"
  self_test_destination="$self_test_dir/installed"
  for directory in appinfo lib templates img js css; do
    mkdir -p "$self_test_source/$directory"
  done
  for asset in appinfo/info.xml js/webdavbackup-main.mjs css/webdavbackup-main.css; do
    printf 'synthetic %s\n' "$asset" > "$self_test_source/$asset"
  done
  "$0" --destination "$self_test_destination" "$self_test_source" webdavbackup
  printf 'deliberate synthetic mismatch\n' > "$self_test_destination/js/webdavbackup-main.mjs"
  if "$0" --verify --destination "$self_test_destination" "$self_test_source" >/dev/null 2>&1; then
    echo "FAIL: provenance negative control accepted a mismatch" >&2
    exit 1
  fi
  echo "ok: provenance negative control rejected a deliberate mismatch"
  exit 0
fi

mode=install
container=""
destination=""
app_name=webdavbackup
app_name_explicit=0
source_dir=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --verify)
      mode=verify
      shift
      ;;
    --container)
      container="${2:?--container requires a value}"
      shift 2
      ;;
    --destination)
      destination="${2:?--destination requires a value}"
      shift 2
      ;;
    --app)
      app_name="${2:?--app requires a value}"
      app_name_explicit=1
      shift 2
      ;;
    *)
      if [[ -z "$source_dir" ]]; then
        source_dir="$1"
      elif [[ "$app_name_explicit" -eq 0 ]]; then
        app_name="$1"
        app_name_explicit=1
      else
        echo "Usage: install-app.sh [--verify] (--container ID | --destination DIR) APP_SOURCE_DIR [APP_NAME]" >&2
        exit 2
      fi
      shift
      ;;
  esac
done

if [[ -z "$source_dir" || ( -z "$container" && -z "$destination" ) || ( -n "$container" && -n "$destination" ) ]]; then
  echo "Usage: install-app.sh [--verify] (--container ID | --destination DIR) APP_SOURCE_DIR [APP_NAME]" >&2
  exit 2
fi
if [[ ! -d "$source_dir" ]]; then
  echo "App source directory does not exist: $source_dir" >&2
  exit 1
fi

app_dir=""
if [[ -n "$container" ]]; then
  app_dir="/var/www/html/apps/$app_name"
else
  app_dir="$destination"
fi

required_directories=(appinfo lib templates img js css)
required_assets=(appinfo/info.xml js/webdavbackup-main.mjs css/webdavbackup-main.css)
optional_directories=(vendor)
optional_files=(composer.json composer.lock)

fail() {
  echo "FAIL: $1" >&2
  exit 1
}

for directory in "${required_directories[@]}"; do
  [[ -d "$source_dir/$directory" ]] || fail "required app directory is missing: $directory (build frontend assets on the runner first)"
done
for asset in "${required_assets[@]}"; do
  [[ -f "$source_dir/$asset" ]] || fail "required app asset is missing: $asset (run npm ci and npm run build on the runner)"
done

if [[ "$mode" == "install" ]]; then
  if [[ -n "$container" ]]; then
    docker exec -u root "$container" mkdir -p "$app_dir"
    for directory in "${required_directories[@]}" "${optional_directories[@]}"; do
      if [[ -d "$source_dir/$directory" ]]; then
        docker cp "$source_dir/$directory" "$container:$app_dir/"
      fi
    done
    for file in "${optional_files[@]}"; do
      if [[ -f "$source_dir/$file" ]]; then
        docker cp "$source_dir/$file" "$container:$app_dir/$file"
      fi
    done
    docker exec -u root "$container" chown -R www-data:www-data "$app_dir"
  else
    mkdir -p "$app_dir"
    for directory in "${required_directories[@]}" "${optional_directories[@]}"; do
      if [[ -d "$source_dir/$directory" ]]; then
        mkdir -p "$app_dir/$directory"
        cp -a "$source_dir/$directory/." "$app_dir/$directory/"
      fi
    done
    for file in "${optional_files[@]}"; do
      if [[ -f "$source_dir/$file" ]]; then
        cp -a "$source_dir/$file" "$app_dir/$file"
      fi
    done
  fi
fi

for asset in "${required_assets[@]}"; do
  source_hash=$(sha256sum "$source_dir/$asset" | awk '{print $1}')
  if [[ -n "$container" ]]; then
    installed_hash=$(docker exec "$container" sha256sum "$app_dir/$asset" | awk '{print $1}')
  else
    installed_hash=$(sha256sum "$app_dir/$asset" | awk '{print $1}')
  fi
  if [[ "$source_hash" != "$installed_hash" ]]; then
    fail "provenance mismatch for $asset: runner=$source_hash installed=$installed_hash"
  fi
  echo "ok: provenance $asset $source_hash"
done

echo "ok: app $app_name installed from the exact source revision"
