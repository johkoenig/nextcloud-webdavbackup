<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Local test instance

Reproducible Nextcloud 34 test instance (Docker Compose) with synthetic data only. All development and tests run against this instance; nothing here touches a
production system.

## Usage

```sh
docker compose up -d
./setup.sh
```

- Web UI: `http://localhost:8080` (admin / admin)
- Test users: `testuser1` .. `testuser3`, password `testuserN-pass`
- Server-side encryption (master key) is enabled by `setup.sh`

Tear down with `docker compose down -v`.
