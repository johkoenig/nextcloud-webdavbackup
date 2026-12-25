<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# Architecture

This overview separates the implemented phase 1 spike from planned functionality. Every planned item is labeled as planned and linked to the issue that
implements it. The user-facing endpoint, authentication, and encryption contract lives in [README.md](../README.md); architecture decisions are recorded as ADRs
in [docs/adr/](adr/).

## Current architecture (phase 1 spike)

The spike is implemented and verified on Nextcloud 34 and 35.

- **Endpoint.** An own Sabre/DAV server is served through Nextcloud's `remote.php` entry point below the `/dav/` prefix at `/remote.php/webdavbackup/dav/`. The
  service root `/remote.php/webdavbackup/` is reserved for future non-DAV endpoints; every path below it without the `/dav/` prefix returns 404 and exposes no
  data. The service is registered via the `<remote>` section in `appinfo/info.xml`; the previous app route `/apps/webdavbackup/dav/` is removed and exposes no
  data. See [ADR-0001](adr/0001-remote-php-endpoint-url.md) and [ADR-0010](adr/0010-dav-prefix-and-reserved-service-root.md).
- **Authentication.** Basic Auth credentials are validated against the app config: a single handle plus an `OCP\Security\IHasher` password hash
  (`basic_auth_handle`, `basic_auth_password_hash`). Only the hash is stored. Until credentials are configured, every request fails closed with 401.
- **Data tree.** The root contains the global `manifest.json` and a `files` app collection. The app contains its own manifest and one collection per configured,
  enabled user ID (`exposed_home_users`, a JSON list). Each user collection separates native home content below `data` from its per-user manifest. Deleted or
  disabled users are skipped fail closed, and old user-centric paths are not present. The raw request path is forwarded to Sabre without decoding or
  reconstruction. See [ADR-0008](adr/0008-app-centric-backup-structure.md).
- **Manifest generation.** Global, per-app, and per-user JSON manifests (version 2) are generated on demand without a cross-request cache. They contain only
  O(1) metadata from the file cache: `Folder::getSize()` and `Folder::getMTime()` are single indexed database lookups, so generation cost is independent of the
  number and size of files. Per-user manifests expose `totalBytes` and `lastModified`; app manifests aggregate users and `totalBytes`. No recursive tree walk
  and no file content reads are performed. Payloads are memoized only within one DAV node instance so response headers and body agree. See
  [ADR-0009](adr/0009-o1-manifest-metadata.md).
- **Layer contract.** Composition roots in `appinfo/` wire adapters (`Dav`, `Controller`, `Settings`, `Routing`, `AppInfo`) to product domains (`Manifest`,
  `Account`, `Auth`) and the shared `AppId` contract. Dependencies flow only downward. Manifest business logic and domain exceptions live in `lib/Manifest`;
  `ManifestErrorTranslator` preserves the public Sabre contract at the adapter boundary. Invalid `exposed_home_users` configuration returns a sanitized HTTP 500
  DAV error instead of an incomplete backup tree. See [ADR-0011](adr/0011-layered-architecture-and-fail-closed-config.md).
- **Read-only enforcement.** Every write method is rejected with 403 after authentication. Authenticated `OPTIONS` advertises only `OPTIONS`, `GET`, `HEAD`, and
  `PROPFIND`. `GET` supports byte ranges (`206`, `416` for unsatisfiable ranges) and streams in bounded chunks limited to the declared `Content-Length`. See
  [ADR-0004](adr/0004-read-only-enforcement.md).
- **Encryption behavior.** Unencrypted content and content decryptable with an enabled master key are streamed as plaintext. Encrypted content that cannot be
  decrypted in the current key mode fails closed with 403 and `X-WebDAV-Backup-Status: unsupported-encryption`; no ciphertext is delivered as a substitute. See
  [ADR-0002](adr/0002-per-user-sse-transition.md).
- **Transitional configuration.** The spike config keys above are a transitional solution and are replaced by the M1 account model.

## Planned M1 functionality

All items in this section are planned and not yet implemented.

- **Admin UI v1 — backup account password** ([#91](https://github.com/johkoenig/nextcloud-webdavbackup/issues/91)): Vue settings page introducing the account
  list model in the app config with the single M1 account `backup` (lowercase); password set/rotate with a 16-character minimum, the instance password-policy
  event as an additional check, and a 32-character generate button; secrets are shown once and never logged. See
  [ADR-0003](adr/0003-token-like-account-handles.md).
- **Authorization model** ([#33](https://github.com/johkoenig/nextcloud-webdavbackup/issues/33)): default full read access to all supported apps (`files`,
  `groupfolders`) and all users, plus deny-list scopes for users, groups, and team folders stored in the app config. See
  [ADR-0003](adr/0003-token-like-account-handles.md).
- **Team folders** ([#34](https://github.com/johkoenig/nextcloud-webdavbackup/issues/34)): team folder mounts through the Groupfolders app API (cross-app API
  with a documented reason), storage-level read-only masks, and the manifest extension for groupfolders nodes.
- **IP pinning** ([#90](https://github.com/johkoenig/nextcloud-webdavbackup/issues/90)): IP/CIDR/DynDNS pinning with fail-closed behavior.
- **Admin UI v2 — exclusion lists** ([#92](https://github.com/johkoenig/nextcloud-webdavbackup/issues/92)): multiselect pickers for users, groups, and team
  folders writing the deny-list configuration.
- **M1 security tests and private acceptance** ([#35](https://github.com/johkoenig/nextcloud-webdavbackup/issues/35)): adversarial security tests and private
  acceptance with standard backup clients on the private test infrastructure.

## Planned beyond M1

- **Calendars, tasks, and contacts as virtual files** (v2): exported as virtual `.ics` / `.vcf` files in the same read-only tree.
- **Deferred items.** Rate limiting and anomaly detection are deferred beyond M1; the deferral and its mitigations are recorded in
  [docs/threat-model.md](threat-model.md).

## Data scope

The backup exposes file-based user content; the exact scope and its exclusions are decided in [ADR-0005](adr/0005-data-scope.md).
