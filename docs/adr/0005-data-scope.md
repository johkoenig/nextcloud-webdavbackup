<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# ADR-0005: The backup exposes file-based user content, not an instance image

- Status: accepted
- Date: 2026-12-21
- Issue: [#34](https://github.com/johkoenig/nextcloud-webdavbackup/issues/34) (team folders),
  [#61](https://github.com/johkoenig/nextcloud-webdavbackup/issues/61) (phase A manifests), [#22](https://github.com/johkoenig/nextcloud-webdavbackup/issues/22)
  (M1 completion)

## Context

The app exposes a read-only WebDAV tree for pull backups. The scope of what this tree contains and excludes must be explicit so that operators do not mistake it
for a complete instance disaster-recovery image.

## Decision

The exposed scope is file-based user content: user home files (phase 1), team folders (planned M1), and calendars, tasks, and contacts as virtual `.ics` /
`.vcf` files (planned v2), plus on-demand JSON manifests with stable IDs (implemented in phase A,
[#61](https://github.com/johkoenig/nextcloud-webdavbackup/issues/61)). Excluded are the instance configuration, the database schema and purely database-backed
app data, the trashbin, file versions, tags, comments, and shares. Deleted users fail closed and disabled users are not exposed. Database-level recovery is
outside the app's product boundary: the app exposes data, and the backup target owns the sync and retention policy.

## Consequences

- The backup is content-complete for the exposed scopes but is not a full instance image; operators need separate means for database-level recovery.
- Exclusions are part of the user-facing contract and must stay synchronized with [README.md](../../README.md).
- Scope changes extend this ADR and the architecture overview together.

## Alternatives considered

Exposing a full instance image including database dumps was rejected: it would move target responsibilities (sync policy, retention, credentials) into the app
and expand the attack surface of an endpoint that already reads complete user homes.
