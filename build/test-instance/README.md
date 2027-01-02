<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# Local test instance

Reproducible Nextcloud 34 and 35 test instances (Docker Compose) with synthetic data only. The Compose harness runs the local DAV and full-cycle suites against
these instances; the CI `settings-api` and `ui-e2e` jobs use server checkouts with `php -S`. Nothing here touches a production system. This directory separates
the pinned pipeline and development harness from the self-contained local Docker deployments. All images are pinned by digest.

## Pipeline and development harness

The pipeline uses `docker-compose.nc34.yml` for NC 34 on port 8080 and `docker-compose.nc35.yml` for NC 35 on port 8081. Workflows copy these files from the
revision pinned in `PINNED_HARNESS_SHA`; rename them only together with a coordinated pin update. The harness also contains `setup.sh`, `regression-test.sh`,
`settings-api-test.py`, `install-app.sh`, `app-readiness.sh`, and `print-sanitized-log.sh`. Build the frontend assets on the runner or development machine with
`npm ci` and `npm run build` before running the acceptance suites. `install-app.sh` copies the complete app revision, including `templates/`, `img/`, and
generated `js/` and `css/` assets, and verifies SHA-256 provenance before tests start. Run `install-app.sh --self-test` for its deliberate-mismatch negative
control.

### Usage

Run `npm ci` and `npm run build` from the repository root first so the exact app checkout contains its generated frontend assets. Then run the suite from
`build/test-instance/`.

NC 34:

```sh
docker compose -f docker-compose.nc34.yml up -d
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
  fresh instance and run `NC_ENCRYPTION_MODE=per-user ./setup.sh test-instance docker-compose.nc34.yml 8080` before
  `./regression-test.sh test-instance docker-compose.nc34.yml 8080 per-user`.
- All fixtures are written through each synthetic user's real WebDAV endpoint. Unencrypted and master-key reads verify the expected bytes; per-user reads verify
  the documented 403 refusal and `unsupported-encryption` header instead of claiming decryption support.
- The regression script checks every write method, exact root/app/user child sets including all manifests, byte identity, owner metadata, deleted homes, and
  trash/version exclusion. Global, app, and per-user JSON manifests are compared with the source inventory; app/user manifests must refuse unreadable per-user
  content with 403. Old user-centric paths must return 404. CI records the sanitized measurements in the job summary. DynDNS is not applicable to the phase 1
  spike because IP pinning is not implemented.

Tear down these instances with `docker compose -f docker-compose.nc34.yml down -v` or `docker compose -p test-instance-nc35 -f docker-compose.nc35.yml down -v`.

### Settings HTTP API and admin UI

The `settings-api` and `ui-e2e` suites use a disposable Nextcloud server checkout rather than the Compose container. From the repository root, install the exact
app and its frontend assets:

```sh
npm ci
npm run build
composer install --no-interaction --no-progress --prefer-dist
build/test-instance/install-app.sh --self-test
build/test-instance/install-app.sh --destination <server>/apps/webdavbackup . webdavbackup
```

`<server>` must be a disposable Nextcloud 34 or 35 checkout with PHP available. Start that server with the CI `php -S` router, then verify app readiness with
bounded polling:

```sh
build/test-instance/app-readiness.sh http://127.0.0.1:8080 webdavbackup
```

The probe checks the core status, settings route, generated asset, and unauthenticated DAV response. Stop the `php -S` process when finished; CI uses an
always-on teardown step.

Run the real-HTTP settings suite with:

```sh
NC_URL=http://127.0.0.1:8080 SERVER_ROOT=<server> NC_ADMIN_USER=admin NC_ADMIN_PASSWORD=admin python3 build/test-instance/settings-api-test.py
```

`SERVER_ROOT` is required for the real `IAppConfig` and `IHasher` state inspection. Synthetic non-admin credentials can be overridden with `NC_NONADMIN_USER`
and `NC_NONADMIN_PASSWORD`.

Run the admin UI suite with:

```sh
NC_URL=http://127.0.0.1:8080 NC_ADMIN_USER=admin NC_ADMIN_PASSWORD=admin E2E_SERVER_ROOT=<server> npm run test:e2e -- --repeat-each=2
```

`E2E_SERVER_ROOT` is required so each test can reset the synthetic account through `occ`. CI passes `--repeat-each=2` on both NC 34 and NC 35; local runs may
omit it for a single pass.

Logs must pass through `build/test-instance/print-sanitized-log.sh`. Playwright artifacts are sanitized by `tests/E2E/support/sanitize_artifacts.py` before
upload: failure reports, screenshots, traces, archives, and sensitive content are suppressed. Raw logs, request data, cookies, and unsanitized artifacts are not
published.

### rclone full cycle

`RUN_RCLONE=1 ./regression-test.sh ... master` additionally requires `rclone` and `python3` on `PATH`. It configures a synthetic WebDAV remote without printing
credentials and creates empty-directory, Unicode-name, and reserved-character fixtures through the synthetic user's real WebDAV endpoint. The destination uses
`files/<user-id>/data/...` plus global, app, and per-user `manifest.json` files. The complete source and destination inventories include every file, directory,
and manifest; native files are compared by path, size, and SHA-256. Manifest JSON is compared semantically with only the on-demand `generated` timestamp
excluded. Negative controls reject extra files, extra empty directories, altered bytes, altered manifest hashes, and nonzero transfer statistics.

The initial pull includes all five manifests. A second unchanged pull excludes only those on-demand manifests and must report zero transferred bytes and zero
transfers for user data. After modifying one source file through user WebDAV, a third full pull must transfer exactly that file plus the five refreshed
manifests, and the regenerated complete inventory must match again.

`NC_LARGE_FILE_BYTES=33554432 ./regression-test.sh ... master` additionally uploads a bounded random synthetic file and verifies the full GET by byte-level
comparison (`cmp`), HEAD metadata, an exact second-MiB Range, a 1024-byte suffix Range, and HTTP 416 for an unsatisfiable Range. The app emits bounded chunks up
to `Content-Length`; the test does not assert or require whole-file buffering. Every direct transfer identity check (fixtures, GET, Range, and post-pull
modification) uses byte-level comparison via `cmp`; shell command substitution is never used to establish byte identity (EG-COD-52).

The blocking Full Cycle workflow runs both modes with master-key SSE once per supported Nextcloud major on every pull request and every push to `main`. It
records the exact app and pinned harness revisions, installs rclone 1.76.0 with a 64 MiB download cap after verifying the official SHA-256 checksum, sanitizes
diagnostics, and always tears down the Compose project with `down -v`.

## Local Docker deployment

The [local-docker/](local-docker/) directory contains exactly two self-contained Compose files. Download one file and deploy it; no other files from this
directory are required.

- NC 34: `local-docker/docker-compose.nc34.yml`, HTTP port 34080, HTTPS port 34443.
- NC 35: `local-docker/docker-compose.nc35.yml`, HTTP port 35080, HTTPS port 35443.

Both variants run one `nextcloud` container with a SQLite database and one volume. Set `APP_SHA` to an exact commit, or mount an app source with
`APP_SOURCE_PATH`; mutable branch-name provisioning is not used. Every container start resets the instance completely: configuration, data including the SQLite
file, apps, certificate, users, and dummy files are recreated. Set `WDB_NO_RESET=1` only for troubleshooting without a reset.

Provisioning installs the app's PHP sources, templates, and generated frontend assets. If the selected source does not contain built assets, the container
builds them with Node.js 24.13.0 (x64 and arm64 archives pinned by SHA-256), `npm ci`, and `npm run build` in a writable temporary copy. A read-only
`APP_SOURCE_PATH` mount is therefore supported; the build does not write to the mounted source. Provisioning stops on the first error and does not start Apache
with a partially installed app or missing frontend assets.

The repository is public; the deployment fetches the exact commit without authentication.

Deploy NC 34 from the directory containing the downloaded file:

```sh
docker compose -p webdavbackup-nc34 -f docker-compose.nc34.yml up -d
docker compose -p webdavbackup-nc34 -f docker-compose.nc34.yml logs -f
```

For NC 35, use project `webdavbackup-nc35` and file `docker-compose.nc35.yml`. The log shows `[wdb-reset]` and `[wdb-setup]` markers, ending with
`Starting Apache now` after provisioning.

- Web UI: `http://<docker-host>:34080` or `https://<docker-host>:34443` for NC 34; use ports 35080/35443 for NC 35 (admin / admin).
- Backup endpoint: `https://<docker-host>:34443/remote.php/webdavbackup/dav/` for NC 34; use port 35443 for NC 35. The handle is `backup` and the password is
  set by `BACKUP_PASSWORD`.
- Test users: `testuser1` .. `testuser3` (password `testuserN-pass`), each with `data/documents/readme.txt`.

The self-signed certificate uses the fixed test name `example.com`, so a browser certificate warning is expected. Trusted domains are wildcarded for this local
test. Use the instance only on a trusted local network and never expose its ports to the internet. A browser GET on the backup root collection answers 501/412
by SabreDAV design; use PROPFIND or a WebDAV client instead.

Tear down a local deployment and its volume with:

```sh
docker compose -p webdavbackup-nc34 -f docker-compose.nc34.yml down -v
```

### Read-only endpoint check

`check-local-endpoint.sh` runs read-only PROPFIND/GET probes and prints a status table. It requires `curl` on the machine running the script and makes no
changes:

```sh
./check-local-endpoint.sh https://localhost:34443
TIMEOUT=60 ./check-local-endpoint.sh https://localhost:34443
```

`HANDLE`, `PASSWORD`, `TIMEOUT`, and `USER` override the synthetic defaults. Exit code 0 means every probe returned its expected status; timeouts and unexpected
statuses count as deviations.
