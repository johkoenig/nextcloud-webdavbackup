<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# WebDAV Backup

> ⚠️ **Alpha stage — not for production use.** This project is in an early alpha phase; do not rely on it for productive data. The first release in the
> Nextcloud App Store will still take a while.

A Nextcloud app (`webdavbackup`) with a simple goal: **back up the data that matters most** — your files, your contacts, your calendars, and later app content
like Kanban boards — with **any WebDAV client** or **rclone**.

## 💡 What this app is about

Your Nextcloud holds data that matters to you: your files, your contacts, your appointments. This app exposes that data as one plain, read-only WebDAV tree, so
you can pull a backup with the tools you already have. No special backup software required.

- **Simple by design.** The backup is an ordinary WebDAV tree. If your client speaks WebDAV, it can back up your Nextcloud.
- **Recovery is manual.** This is explicitly *not* a fully automatic backup-with-restore solution. Bringing your Nextcloud back after a data loss takes manual
  steps — in exchange, the backup itself stays simple and transparent. Simplicity is consciously traded against automation, especially in the recovery case.
- **Read-only.** The app can never change your data; every write attempt is rejected.

## 👥 Who this is for

This app targets **small Nextcloud instances** — up to about ten users, typically run by a single person in their spare time for family, friends, or a small
group. It is deliberately **not** aimed at large commercial installations.

## Status

Pre-alpha proof of concept (0.x). Not in the Nextcloud App Store yet. The implemented phase 1 spike and its limitations are described under
[Spike endpoint (phase 1)](#spike-endpoint-phase-1); planned M1/M2 functionality is labeled as planned and linked to its implementation issue throughout this
document. The [roadmap](docs/roadmap.md) links the four roadmap umbrellas, [docs/architecture.md](docs/architecture.md) separates implemented from planned
behavior, and architecture decisions are recorded in [docs/adr/](docs/adr/).

Calendars, tasks, and contacts are planned to be exported as virtual `.ics` / `.vcf` files (v2); team folders are planned for M1
([#34](https://github.com/johkoenig/nextcloud-webdavbackup/issues/34)).

## 🚀 Usage

Install into `apps/` of a supported Nextcloud instance and enable the app. For a Git clone or source archive, build the required frontend assets before enabling
the app:

```sh
npm ci
npm run build
```

The generated `js/` and `css/` directories are runtime assets and are intentionally not committed. App Store packaging must run the same build before creating
the installable archive. The current support window is **Nextcloud 34 (minimum) through Nextcloud 35 (maximum)**; the machine-readable bounds are declared in
`appinfo/info.xml`. On a fresh installation the DAV endpoint at `/remote.php/webdavbackup/dav/` is registered automatically via the `<remote>` section in
`appinfo/info.xml`. Instances that already had the app enabled before this change register the service explicitly once:
`occ config:app:set core remote_webdavbackup --value="webdavbackup/appinfo/v1/dav.php"`. Until a backup account is configured, the endpoint answers every
request with 401. Point your backup client at:

```text
https://<your-nextcloud>/remote.php/webdavbackup/dav/
```

User home directories are exposed as read-only mounts below `files/<user-id>/data/`. Global, per-app, and per-user JSON manifests describe the app list, user
list, and O(1) metadata (total bytes, last modified) from the file cache — no recursive file inventory, so PROPFIND response times are independent of dataset
size ([#68](https://github.com/johkoenig/nextcloud-webdavbackup/issues/68)). The backup tree uses technical app IDs at the top level and separates native
content from JSON metadata. Manifests are generated on demand without a cross-request cache:

```text
/remote.php/webdavbackup/dav/
├── manifest.json                  # Global app list and app count
└── files/
    ├── manifest.json              # User list and total bytes
    └── <user-id>/
        ├── data/                  # Native file content
        │   ├── documents/
        │   └── ...
        └── manifest.json          # Total bytes and last modified (O(1) metadata)
```

The DAV tree lives below the `/dav/` prefix. The service root `/remote.php/webdavbackup/` is reserved for future non-DAV endpoints (for example a status or
health endpoint); every path below it without the `/dav/` prefix — including the un-prefixed DAV paths of earlier revisions — returns 404 and exposes no data
([#84](https://github.com/johkoenig/nextcloud-webdavbackup/issues/84)). The namespace decision is recorded in
[ADR-0010](docs/adr/0010-dav-prefix-and-reserved-service-root.md).

Example pull with rclone (the destination contains the same tree, including all `manifest.json` files):

```sh
rclone sync webdav: /backups/nextcloud --webdav-url https://<your-nextcloud>/remote.php/webdavbackup/dav/ --webdav-username <account> --webdav-password <password> --webdav-vendor owncloud
```

## Spike endpoint (phase 1)

The app currently exposes a spike-stage WebDAV endpoint at `/remote.php/webdavbackup/dav/`
([#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12), [#84](https://github.com/johkoenig/nextcloud-webdavbackup/issues/84)). It serves the
configured user homes read-only below `files/<user-id>/data/` (all write methods return 403) and requires Basic Auth against the app config. The old
user-centric `/<user-id>/...` paths return 404. Authenticated `OPTIONS` requests advertise only `OPTIONS`, `GET`, `HEAD`, and `PROPFIND`. `HEAD` returns
metadata without a body; `GET` supports byte ranges with `206` and `Content-Range`, while unsatisfiable ranges return `416`.

Unencrypted files and files protected by a master key are streamed as plaintext in bounded chunks, limited to the declared `Content-Length`. Files protected by
per-user keys are not supported in phase 1: content reads and per-file metadata reads fail closed with HTTP 403 and
`X-WebDAV-Backup-Status: unsupported-encryption`. App and per-user manifests fail closed the same way because folder sizes would reflect ciphertext bytes. The
global manifest remains readable because it contains only the app list. These files are not part of a usable content backup. If Nextcloud cannot open a
requested file stream or another non-DAV failure occurs, the endpoint fails closed with a sanitized HTTP 500 DAV error without internal exception details. The
long-term recovery design is tracked in [#41](https://github.com/johkoenig/nextcloud-webdavbackup/issues/41).

When two sibling entries in one folder differ only by letter case (for example `Documents/` and `documents/`), the backup tree fails closed: every PROPFIND,
GET, or HEAD at or below the colliding collection returns HTTP 403 with a DAV error message that names both colliding paths relative to the backup root (for
example `files/<user-id>/data/Documents/` and `files/<user-id>/data/documents/`) and asks to resolve the collision manually before backup. This prevents silent
data loss when restoring to a case-insensitive filesystem (Windows, default macOS). Manifests are unaffected because they use O(1) folder metadata. The decision
is recorded in [ADR-0012](docs/adr/0012-fail-closed-case-insensitive-collisions.md) ([#96](https://github.com/johkoenig/nextcloud-webdavbackup/issues/96)).

The endpoint runs through Nextcloud's `remote.php` entry point, which bootstraps the server without running the core login handling. This is required because
the core would otherwise reject the app-specific Basic Auth credentials with a 401 before routing
([#23](https://github.com/johkoenig/nextcloud-webdavbackup/issues/23)). The service registration is declared in `appinfo/info.xml`
(`<remote><webdavbackup>appinfo/v1/dav.php</webdavbackup></remote>`) and applied automatically by Nextcloud's installer when the app is enabled for the first
time (or re-enabled after a disable). The architecture decision is recorded in
[docs/adr/0001-remote-php-endpoint-url.md](docs/adr/0001-remote-php-endpoint-url.md).

The previous app-route URL `/apps/webdavbackup/dav/` is removed. It never served data (the core login handling rejected every authenticated request with 401
before routing); requests to it now receive the standard Nextcloud 404 response and expose no data.

### Backup account password (admin UI)

The backup account password is managed through the admin settings page (**Administration settings → WebDAV Backup**). M1 ships with exactly one backup account,
handle `backup` (lowercase); the account list model is final and further accounts are added post-M1 without a model change
([ADR-0003](docs/adr/0003-token-like-account-handles.md), [#91](https://github.com/johkoenig/nextcloud-webdavbackup/issues/91)).

- **Set / rotate password:** minimum length 16 characters; the instance password policy is honoured where available (via
  `OCP\Security\Events\ValidatePasswordPolicyEvent`), but the app's own minimum-length rule stays authoritative because the instance policy is optional.
- **Generate:** produces a 32-character password from upper/lowercase letters and digits via `OCP\Security\ISecureRandom`; the alphabet excludes `:` (the Basic
  Auth separator).
- The newly set secret is displayed exactly once and never logged; only the `OCP\Security\IHasher` hash is stored in the app config account list.
- Backup handles never appear in the Nextcloud user list or share search; no Nextcloud user lifecycle applies to them.

The app config account list is authoritative; no transitional configuration is read. The exposed homes remain configured via `occ` for now:

```sh
occ config:app:set webdavbackup exposed_home_users --value='["<user-one>", "<user-two>"]'
```

Deleted or disabled users are skipped (fail closed). The value must be a JSON list of non-empty user IDs; a missing value, an empty value, or `[]` exposes no
user homes. Malformed JSON, non-list values, and invalid entries fail closed with HTTP 500 and a sanitized DAV error instead of returning an incomplete backup
tree ([ADR-0011](docs/adr/0011-layered-architecture-and-fail-closed-config.md)). The M1 authorization model with deny-list scopes is tracked in
[#33](https://github.com/johkoenig/nextcloud-webdavbackup/issues/33); optional per-account IP pinning (IP, CIDR, DynDNS, fail closed) is tracked in
[#90](https://github.com/johkoenig/nextcloud-webdavbackup/issues/90).

## Development

See [AGENTS.md](AGENTS.md) and the [testing strategy](docs/testing-strategy.md) for the suite structure and test-to-issue coverage map. A reproducible local
test instance with synthetic data only is provided under `build/test-instance/`. After starting the instance and running `setup.sh`, the focused real-HTTP
regression test for the DAV endpoint (issue #23) runs with:

```sh
cd build/test-instance
./regression-test.sh
```

The optional `RUN_RCLONE=1` mode also verifies complete file/directory/JSON-manifest inventories, unchanged user-data and single-file modification pulls, and
special-character fixtures. On-demand manifests are excluded only from the unchanged user-data transfer measurement and are validated separately by semantic
JSON comparison. `NC_LARGE_FILE_BYTES=33554432` adds streamed large-file and Range checks. The blocking Full Cycle workflow runs both modes on NC 34 and NC 35;
see [the test-instance guide](build/test-instance/README.md) for both Compose variants and the pinned CI setup.

### Frontend development

The admin UI uses Vue 3, `@nextcloud/vue` and the official Nextcloud Vite configuration. Generated assets in `js/` and `css/` are build output and are not
committed. Install the locked dependencies and run the frontend gates with:

```sh
npm ci
npm run lint
npm run stylelint
npm run build
```

The Playwright suite uses a running Nextcloud test instance and synthetic credentials only:

```sh
NC_URL=http://127.0.0.1:8080 NC_ADMIN_USER=admin NC_ADMIN_PASSWORD=admin npm run test:e2e
```

## Authors

See [AUTHORS.md](AUTHORS.md) for contributors and copyright attribution.
