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
- The regression script checks every write method, exact home sets, byte identity, owner metadata, deleted homes, and trash/version exclusion. CI records the
  sanitized measurements in the job summary. DynDNS is not applicable to the phase 1 spike because IP pinning is not implemented.

## rclone full cycle

`RUN_RCLONE=1 ./regression-test.sh ... master` additionally requires `rclone` and `python3` on `PATH`. It configures a synthetic WebDAV remote without printing
credentials, pulls the complete backup tree, and compares every destination file with a source manifest containing path, size, and SHA-256. A second unchanged
pull must report zero transferred bytes and zero transfers. Negative controls reject extra files and nonzero transfer statistics.

The blocking Full Cycle workflow runs this mode with master-key SSE once per supported Nextcloud major on every pull request and every push to `main`. It
records the exact app and pinned harness revisions, installs rclone 1.76.0 with a 64 MiB download cap after verifying the official SHA-256 checksum, sanitizes
diagnostics, and always tears down the Compose project with `down -v`.

Tear down local instances with `docker compose down -v` or `docker compose -p test-instance-nc35 -f docker-compose.nc35.yml down -v`.
