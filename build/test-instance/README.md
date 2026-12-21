<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Local test instance

Reproducible Nextcloud 34 and 35 test instances (Docker Compose) with synthetic data only. All development and tests run against these instances; nothing here
touches a production system. NC 34 uses `docker-compose.yml` on port 8080, and NC 35 uses `docker-compose.nc35.yml` on port 8081. All images are pinned by
digest.

## Usage

NC 34:

```sh
docker compose up -d
./setup.sh
./regression-test.sh
```

NC 35:

```sh
docker compose -p test-instance-nc35 -f docker-compose.nc35.yml up -d
./setup.sh test-instance-nc35 docker-compose.nc35.yml 8081
./regression-test.sh test-instance-nc35 docker-compose.nc35.yml 8081 master
```

- Web UI: `http://localhost:8080` or `http://localhost:8081` (admin / admin)
- Test users: `testuser1` .. `testuser3`, password `testuserN-pass`
- The setup defaults to master-key encryption. Use `NC_ENCRYPTION_MODE=none` for the Nextcloud default without SSE. For the per-user-key measurement, start a
  fresh instance and run `NC_ENCRYPTION_MODE=per-user ./setup.sh test-instance docker-compose.yml 8080` before
  `./regression-test.sh test-instance docker-compose.yml 8080 per-user`.
- All fixtures are written through each synthetic user's real WebDAV endpoint. Unencrypted and master-key reads verify the expected bytes; per-user reads verify
  the documented 403 refusal and `unsupported-encryption` header instead of claiming decryption support.
- The regression script checks every write method, exact root/app/user child sets including all manifests, byte identity, owner metadata, deleted homes, and
  trash/version exclusion. Global, app, and per-user JSON manifests are compared with the source inventory; app/user manifests must refuse unreadable per-user
  content with 403. Old user-centric paths must return 404. CI records the sanitized measurements in the job summary. DynDNS is not applicable to the phase 1
  spike because IP pinning is not implemented.

## rclone full cycle

`RUN_RCLONE=1 ./regression-test.sh ... master` additionally requires `rclone` and `python3` on `PATH`. It configures a synthetic WebDAV remote without printing
credentials and creates empty-directory, Unicode-name, and reserved-character fixtures through the synthetic user's real WebDAV endpoint. The destination uses
`files/<user-id>/data/...` plus global, app, and per-user `manifest.json` files. The complete source and destination inventories include every file, directory,
and manifest; native files are compared by path, size, and SHA-256. Manifest JSON is compared semantically with only the on-demand `generated` timestamp
excluded. Negative controls reject extra files, extra empty directories, altered bytes, altered manifest hashes, and nonzero transfer statistics.

The initial pull includes all five manifests. A second unchanged pull excludes only those on-demand manifests and must report zero transferred bytes and zero
transfers for user data. After modifying one source file through user WebDAV, a third full pull must transfer exactly that file plus the five refreshed
manifests, and the regenerated complete inventory must match again.

`NC_LARGE_FILE_BYTES=33554432 ./regression-test.sh ... master` additionally uploads a bounded random synthetic file and verifies the full GET by SHA-256, HEAD
metadata, an exact second-MiB Range, a 1024-byte suffix Range, and HTTP 416 for an unsatisfiable Range. The app emits bounded chunks up to `Content-Length`; the
test does not assert or require whole-file buffering.

The blocking Full Cycle workflow runs both modes with master-key SSE once per supported Nextcloud major on every pull request and every push to `main`. It
records the exact app and pinned harness revisions, installs rclone 1.76.0 with a 64 MiB download cap after verifying the official SHA-256 checksum, sanitizes
diagnostics, and always tears down the Compose project with `down -v`.

Tear down local instances with `docker compose down -v` or `docker compose -p test-instance-nc35 -f docker-compose.nc35.yml down -v`.

## Synology Container Manager variants (issue #32)

`docker-compose.synology.yml` (NC 34, host ports 34080/34443) and `docker-compose.synology.nc35.yml` (NC 35, host ports 35080/35443) are self-contained
single-container variants for the Synology Container Manager GUI. Place the file as `docker-compose.yml` in the project folder (no copy-paste needed), set
`GITHUB_TOKEN` to a fine-grained PAT with Contents: Read on this repository, and start the project. The database is SQLite (`SQLITE_DATABASE`); its file lives
inside the data directory, so no database container is needed. Every container start resets the instance completely: the wrapper wipes `/var/www/html` (config,
data including the SQLite file, apps), the image entrypoint reinstalls (its initialization gate is opened via `NEXTCLOUD_UPDATE=1`, because it otherwise only
runs when the first command argument starts with `apache`), the app is cloned fresh from `APP_BRANCH`, and certificate, synthetic users and dummy files are
recreated. Each start therefore takes several minutes until the server responds; `WDB_NO_RESET=1` keeps the existing state for troubleshooting. All values are
synthetic, the certificate uses the fixed test name `example.com`, and no personal infrastructure data (hostname, domain, IP) is stored in these files. The
34xxx/35xxx port ranges let both variants run side by side. HTTP is served on the first port, HTTPS on the second; the server answers only once the log shows
`[wdb-setup] Starting Apache now`. The MariaDB-based harness above remains the reference for acceptance testing; these variants are the quick manual test on a
NAS.
