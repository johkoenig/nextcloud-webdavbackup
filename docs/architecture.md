<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Architecture

This overview separates the implemented phase 1 spike from planned functionality. Every planned item is labeled as planned and linked to the issue that
implements it. The user-facing endpoint, authentication, and encryption contract lives in [README.md](../README.md); architecture decisions are recorded as ADRs
in [docs/adr/](adr/).

## Current architecture (phase 1 spike)

The spike is implemented and verified on Nextcloud 34 and 35.

- **Endpoint.** An own Sabre/DAV server is served through Nextcloud's `remote.php` entry point at `/remote.php/webdavbackup/`. The service is registered via the
  `<remote>` section in `appinfo/info.xml`; the previous app route `/apps/webdavbackup/dav/` is removed and exposes no data. See
  [ADR-0001](adr/0001-remote-php-endpoint-url.md).
- **Authentication.** Basic Auth credentials are validated against the app config: a single handle plus an `OCP\Security\IHasher` password hash
  (`basic_auth_handle`, `basic_auth_password_hash`). Only the hash is stored. Until credentials are configured, every request fails closed with 401.
- **Data tree.** The root contains a `files` app collection. Each configured, enabled user ID (`exposed_home_users`, a JSON list) has a user collection whose
  `data` subcollection contains the native home content. Deleted or disabled users are skipped fail closed, and old user-centric paths are not present. The raw
  request path is forwarded to Sabre without decoding or reconstruction. See [ADR-0008](adr/0008-app-centric-backup-structure.md).
- **Read-only enforcement.** Every write method is rejected with 403 after authentication. Authenticated `OPTIONS` advertises only `OPTIONS`, `GET`, `HEAD`, and
  `PROPFIND`. `GET` supports byte ranges (`206`, `416` for unsatisfiable ranges) and streams in bounded chunks limited to the declared `Content-Length`. See
  [ADR-0004](adr/0004-read-only-enforcement.md).
- **Encryption behavior.** Unencrypted content and content decryptable with an enabled master key are streamed as plaintext. Encrypted content that cannot be
  decrypted in the current key mode fails closed with 403 and `X-WebDAV-Backup-Status: unsupported-encryption`; no ciphertext is delivered as a substitute. See
  [ADR-0002](adr/0002-per-user-sse-transition.md).
- **Transitional configuration.** The spike config keys above are a transitional solution and are replaced by the M1 account model.

## Planned phase A functionality

- **JSON manifests** ([#61](https://github.com/johkoenig/nextcloud-webdavbackup/issues/61)): on-demand global, per-app, and per-user manifests with stable IDs,
  ETags, SHA-256 hashes, sizes, and timestamps, generated without caching in phase A.

## Planned M1 functionality

All items in this section are planned and not yet implemented.

- **Backup accounts and authorization profiles** ([#33](https://github.com/johkoenig/nextcloud-webdavbackup/issues/33)): multiple token-like handles with
  password hashes in the app config, no Nextcloud user-backend entries, full-access default profiles plus allow/deny scopes. See
  [ADR-0003](adr/0003-token-like-account-handles.md).
- **Team folders, IP pinning, and admin UI** ([#34](https://github.com/johkoenig/nextcloud-webdavbackup/issues/34)): team folder mounts through the public API,
  IP/CIDR/DynDNS pinning with fail-closed behavior, storage-level read-only masks, and a Vue admin UI.
- **M1 security tests and private acceptance** ([#35](https://github.com/johkoenig/nextcloud-webdavbackup/issues/35)): adversarial security tests and private
  acceptance with standard backup clients on the private test infrastructure.

## Planned beyond M1

- **Calendars, tasks, and contacts as virtual files** (v2): exported as virtual `.ics` / `.vcf` files in the same read-only tree.
- **Deferred items.** Rate limiting and anomaly detection are deferred beyond M1; the deferral and its mitigations are recorded in
  [docs/threat-model.md](threat-model.md).

## Data scope

The backup exposes file-based user content; the exact scope and its exclusions are decided in [ADR-0005](adr/0005-data-scope.md).
