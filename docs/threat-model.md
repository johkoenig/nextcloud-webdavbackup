<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Threat model

The backup endpoint can read complete user homes, so its threats and mitigations are recorded here. Every implemented mitigation is verified against the code
and workflows at the documented head and links to its implementation and test issues; planned and deferred items are explicitly marked and never claimed as
implemented. The user-facing contract lives in [README.md](../README.md), and the architecture decisions are recorded in [docs/adr/](adr/).

Assets: the exposed file content, the backup credentials, and the app config that stores them. Attack surfaces: the network endpoint, the backup target, and the
log and CI surfaces.

## Credential leakage

- Threat: backup credentials are disclosed through logs, CI output, responses, or config backups.
- Implemented: only `OCP\Security\IHasher` password hashes are stored, never plaintext; the endpoint fails closed with 401 until credentials are configured
  ([#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12)); logs and job summaries are sanitized with redaction negative controls
  ([#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25)); the rclone test configuration never prints credentials.
- Planned M1: server-side secret generation with `OCP\Security\ISecureRandom`, one-time exposure through the approved admin workflow, and rotation that
  invalidates the old secret ([#33](https://github.com/johkoenig/nextcloud-webdavbackup/issues/33), [ADR-0003](adr/0003-token-like-account-handles.md)).
- Residual risk: the app config contains hash material, so config backups must protect it accordingly (ADR-0003).

## Cross-user reads

- Threat: a backup account reads homes or folders outside its intended scope.
- Implemented: an explicit allowlist of exposed user IDs below the `files` app; deleted or disabled users are skipped fail closed; exact app and user sets are
  verified in real-HTTP tests ([#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12),
  [#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25), [#60](https://github.com/johkoenig/nextcloud-webdavbackup/issues/60)).
- Planned M1: authorization profiles with allow/deny scopes for users, groups, and team folders, applying on the next request
  ([#33](https://github.com/johkoenig/nextcloud-webdavbackup/issues/33)); team folder scopes
  ([#34](https://github.com/johkoenig/nextcloud-webdavbackup/issues/34)).

## Write attempts

- Threat: the backup target or an attacker modifies, deletes, or renames source data through the endpoint.
- Implemented: every write method returns 403 after authentication, authenticated `OPTIONS` advertises only the read-only method set, and every phase 1 write
  method is tested ([#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12), [#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25),
  [ADR-0004](adr/0004-read-only-enforcement.md)).
- Planned M1: storage-level read-only masks as defense in depth below the DAV layer ([#34](https://github.com/johkoenig/nextcloud-webdavbackup/issues/34),
  [ADR-0004](adr/0004-read-only-enforcement.md)).

## Path traversal

- Threat: crafted request paths escape the exposed tree or reach other users' data.
- Implemented: the raw request path is forwarded to Sabre without decoding or reconstruction; encoded and decoded traversal at the app-centric depth fails
  closed with 404, old user-centric paths expose no resource, and reserved-character names remain intact
  ([#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25), [#60](https://github.com/johkoenig/nextcloud-webdavbackup/issues/60),
  [ADR-0008](adr/0008-app-centric-backup-structure.md)).

## Logging and diagnostics

- Threat: secrets or personal data leak through logs, diagnostics, or CI job summaries.
- Implemented: `build/test-instance/print-sanitized-log.sh` uses structured field selection and redaction with negative controls; CI records only sanitized
  measurements ([#15](https://github.com/johkoenig/nextcloud-webdavbackup/issues/15), [#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25)).

## Encryption implications

- Threat: encrypted content is silently unreadable, or ciphertext is mistaken for a usable backup.
- Implemented: content decryptable with an enabled master key streams as plaintext; content that cannot be decrypted in the current key mode fails closed with
  403 and `X-WebDAV-Backup-Status: unsupported-encryption`; no ciphertext is delivered as a substitute
  ([#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12), [ADR-0002](adr/0002-per-user-sse-transition.md)). Per-user manifest hashing uses the
  same plaintext stream. App and per-user manifests fail closed with the same 403 instead of inventorying unreadable content, while the global manifest exposes
  only the app list ([#61](https://github.com/johkoenig/nextcloud-webdavbackup/issues/61)). The long-term per-user-key recovery design is tracked in
  [#41](https://github.com/johkoenig/nextcloud-webdavbackup/issues/41).

## IP pinning (planned M1, not yet implemented)

- Threat: stolen credentials are used from arbitrary networks.
- Status: **planned, not implemented in phase 1.** M1 will add IP, CIDR, and DynDNS pins with IPv4/IPv6 rules, a bounded DynDNS cache, and fail-closed behavior
  ([#34](https://github.com/johkoenig/nextcloud-webdavbackup/issues/34)). Until M1, the app enforces no network restriction; this is an explicitly accepted gap
  of the pre-alpha stage, not a claimed mitigation.

## Rate limiting (deferred beyond M1)

- Threat: brute-force attempts or abusive pull load against the endpoint.
- Status: **deferred beyond M1; no app-level rate limiting exists in phase 1.** The deferral is explicit: limiting parameters (requests per account and window,
  byte limits) remain open and will be fixed with the implementing issue, and cross-account detection requires the traffic table planned with the same backlog
  item. No interim app-level mitigation exists in phase 1; the endpoint should only be reachable from trusted networks until then. On-demand manifests enumerate
  current metadata and per-user manifests hash the current content, so they do not expand the set of data readable by the backup account but do increase the
  cost of a single authenticated request.

## Pre-public verification

Before any visibility change, the final pre-public audit covers anonymization, secrets, and the full git history including every ref that would become public
([#14](https://github.com/johkoenig/nextcloud-webdavbackup/issues/14)). It is preceded by the private test infrastructure
([#32](https://github.com/johkoenig/nextcloud-webdavbackup/issues/32)) and the pre-alpha PoC verification
([#29](https://github.com/johkoenig/nextcloud-webdavbackup/issues/29)) under the publication umbrella
([#21](https://github.com/johkoenig/nextcloud-webdavbackup/issues/21)).
