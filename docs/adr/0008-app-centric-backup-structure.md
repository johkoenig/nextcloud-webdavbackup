<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# ADR-0008: App-centric backup structure with separated data and native formats

- Status: accepted
- Date: 2026-12-21
- Issue: [#58](https://github.com/johkoenig/nextcloud-webdavbackup/issues/58) (umbrella), [#59](https://github.com/johkoenig/nextcloud-webdavbackup/issues/59)
  (architecture decision)

## Context

The phase 1 spike exposes user homes directly below the backup root. User IDs and future technical app IDs would share one namespace, so new data sources could
collide with existing user paths. The tree also lacks a separate namespace for backup metadata alongside content.

Backup data must remain importable without conversion where a native or standard exchange format exists. Database-level recovery is outside the product boundary
defined in [ADR-0005](0005-data-scope.md), and the endpoint remains read-only as defined in [ADR-0004](0004-read-only-enforcement.md).

## Decision

1. **Top level = technical app ID.** Top-level collections use stable Nextcloud app IDs such as `files`, `dav`, and `groupfolders`. New apps are added as new
   top-level collections without changing existing client paths.
1. **`data/` separates content from metadata.** Each app/user/folder node places native content below `data/`; manifests and future metadata such as ACLs and
   shares remain siblings of `data/` and can evolve independently.
1. **Manifest format = JSON.** Manifests are metadata and tables of content, not user-data exports. They exist at three levels: global `/manifest.json`, per-app
   `/files/manifest.json`, and per-node `/files/<user-id>/manifest.json`. They can contain stable IDs, ETags, SHA-256 hashes, sizes, and timestamps. Manifests
   are generated on demand without a cross-request cache; one DAV node instance memoizes its payload only to keep response headers and body consistent. App
   totals use metadata without reading file content. Per-user content hashes use the same plaintext stream and encryption refusal as native file reads.
1. **User data format = native or standard.** Original files remain unchanged for `files/`. CalDAV and CardDAV data use `.ics` and `.vcf`; where no native or
   standard exchange format exists, JSON is the fallback. These formats keep backup and later restore imports conversion-free; they do not make the backup
   endpoint writable.
1. **No SQL dumps.** Database-level recovery is excluded because schemas and instance-specific IDs vary across Nextcloud versions and all-or-nothing restores
   contradict ADR-0005.
1. **Pre-release restructure.** The path change from `/<user-id>/` to `/files/<user-id>/data/` happens before the first stable release. It is not a SemVer
   breaking change, and the changelog describes the final product state rather than the development journey.

Phase A implements only the `files/` app. Further apps are added additively under their own technical app IDs in M1 and later phases.

## Consequences

- Existing spike paths are replaced before the first stable release; old user-centric paths must not expose data.
- Content and metadata can evolve independently without overloading user-data formats.
- Backup clients receive stable app-centric paths and manifests that support change-aware pulls.
- User-facing documentation, tests, and the changelog must describe the app-centric final state.

## Alternatives considered

- **User-centric top level:** Rejected because future app folders could collide with user IDs and no metadata namespace exists.
- **SQL dumps for database-backed apps:** Rejected because of version-specific schemas, instance-specific IDs, all-or-nothing restore, and ADR-0005.
- **Separate top-level calendar and contacts collections:** Rejected in favor of the technical `dav` backend ID because calendar, contacts, and tasks frontends
  are interchangeable while the backend holds the data.
