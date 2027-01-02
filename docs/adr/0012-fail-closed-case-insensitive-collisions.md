<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# ADR-0012: Fail-closed case-insensitive name collisions in the backup DAV tree

- Status: accepted
- Date: 2027-01-01
- Issue: [#96](https://github.com/johkoenig/nextcloud-webdavbackup/issues/96)

## Context

Nextcloud allows two sibling entries whose names differ only by letter case (for example `Documents/` created by provisioning and `documents/` created through
the UI) whenever the server filesystem is case-sensitive. The backup DAV tree exposes both entries, but on case-insensitive target filesystems (Windows, default
macOS) a backup or restore would map both to the same path: files would be silently overwritten or lost. Detecting the collision only on the restore side is too
late, because the data loss already happened during the pull.

The endpoint contract needs a fail-closed behavior that names the colliding entries so a backup operator can resolve them manually before retrying.

## Decision

1. **Collision detection happens while building the DAV tree.** Every collection that assembles its children from dynamic names — `HomeDirectoryNode` for user
   content below `data/` and `FilesAppCollection` for exposed user homes next to the app manifest — runs its child names through the shared `CaseCollisionGuard`
   before the tree is emitted. Names are compared with Unicode case folding (`mb_strtolower`); two entries whose folded names are equal — including identical
   names — are a collision. The check runs before any child is wrapped, so no partial tree is ever emitted.
2. **The collision fails closed with HTTP 403.** `CaseInsensitiveNameCollision` extends Sabre's `Forbidden` and is raised from the collection that contains the
   colliding siblings. Every request that walks through or lists that collection (PROPFIND, GET, HEAD) receives 403 until the collision is resolved manually.
3. **The error message names both colliding DAV paths.** The message lists both paths relative to the backup root (for example `files/<user-id>/data/Documents/`
   and `files/<user-id>/data/documents/`; collections carry a trailing slash, files do not) and instructs the operator to resolve the collision manually before
   backup. Collection constructors thread the DAV path of each collection down the tree so the message can name full paths. `DavInvoker` passes this message
   through, like the existing `UnsupportedEncryptedContent` contract; all other exception messages remain sanitized.
4. **Manifests are unaffected.** Global, app, and user manifests use O(1) folder metadata (ADR-0008/ADR-0009) and never walk the entry tree, so they neither
   detect nor hide collisions. The collision contract applies to the DAV entry tree only.
5. **No automatic resolution.** Renaming user folders or resolving collisions on the restore side is out of scope; the operator resolves the collision in
   Nextcloud manually.

## Consequences

- A backup of a user whose `data/` tree contains a case-insensitive collision fails with HTTP 403 until the operator renames or removes one of the colliding
  entries; after manual resolution the tree works again without any app change.
- The 403 message intentionally exposes both colliding DAV paths to the authenticated backup client. These paths are part of the backup tree the client can
  already list, so no additional information is disclosed.
- `README.md`, the unit and integration tests, the real-HTTP regression negative control, and the changelog are updated atomically with this decision.
- The detection cost is one folded-name map per listed folder; listings stay linear in the number of children.

## Alternatives considered

- **Silently skipping one of the colliding entries:** Rejected because it produces a successful but incomplete backup — the exact failure mode ADR-0011
  eliminated for invalid configuration.
- **HTTP 500 instead of 403:** Rejected because a case-variant sibling pair is a data condition the backup operator must resolve, not a server defect; 403 with
  a descriptive message matches the issue contract and the existing encryption-refusal pattern.
- **Detection only during restore:** Rejected because the overwrite already happened at pull time on case-insensitive targets.
- **Unicode normalization (NFC/NFD) collisions:** Out of scope for this decision; macOS also folds normalization forms, but the issue scope covers
  case-insensitive name collisions only. A future issue can extend the folded comparison if needed.
