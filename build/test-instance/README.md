<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Local test instance

Reproducible Nextcloud 34 test instance (Docker Compose) with synthetic data only. All development and tests run against this instance; nothing here touches a
production system.

## Usage

```sh
docker compose up -d
./setup.sh
./regression-test.sh
```

- Web UI: `http://localhost:8080` (admin / admin)
- Test users: `testuser1` .. `testuser3`, password `testuserN-pass`
- Server-side encryption with a master key is enabled by default. For the per-user-key measurement, start a fresh instance and run
  `NC_ENCRYPTION_MODE=per-user ./setup.sh test-instance docker-compose.yml 8080` before `./regression-test.sh test-instance docker-compose.yml 8080 per-user`.
- All fixtures are written through each synthetic user's real WebDAV endpoint. Master-key reads verify decrypted bytes; per-user reads verify the documented 403
  refusal and `unsupported-encryption` header instead of claiming decryption support.
- The regression script checks every write method, exact home sets, byte identity, owner metadata, deleted homes, and trash/version exclusion. CI records the
  sanitized measurements in the job summary. DynDNS is not applicable to the phase 1 spike because IP pinning is not implemented.

Tear down with `docker compose down -v`.
