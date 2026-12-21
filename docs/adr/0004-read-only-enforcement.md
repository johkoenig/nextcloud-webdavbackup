<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# ADR-0004: Read-only enforcement fails closed at every layer

- Status: accepted
- Date: 2026-12-21
- Issue: [#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12) (phase 1), [#34](https://github.com/johkoenig/nextcloud-webdavbackup/issues/34)
  (storage-level enforcement in M1)

## Context

The endpoint can read complete user homes. A backup target must never be able to modify, delete, or rename source data through this endpoint, and write attempts
must fail closed rather than degrade silently.

## Decision

Read-only is enforced at every layer the request passes. In phase 1 the DAV layer rejects every write method with 403 after authentication, and authenticated
`OPTIONS` responses advertise only `OPTIONS`, `GET`, `HEAD`, and `PROPFIND`. M1 adds storage-level read-only permission masks so that writes are refused below
the DAV layer as well. No layer silently falls back to write access, ciphertext, or direct filesystem access.

## Consequences

- Clients receive a definite 403 for every write attempt in every implemented layer.
- M1 provides defense in depth: a DAV-layer bypass would still hit the storage-level mask.
- Read-only behavior is part of the user-facing contract in [README.md](../../README.md) and is covered by unit, real-HTTP, and acceptance tests.

## Alternatives considered

Relying on client discipline was rejected: the endpoint must enforce read-only itself. Mapping the backup account to Nextcloud user permissions was rejected:
the backup account is not a Nextcloud user and must not gain one.
