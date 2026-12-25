<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# ADR-0009: O(1) manifest metadata instead of recursive file inventory

- Status: accepted
- Date: 2026-12-22
- Issue: [#68](https://github.com/johkoenig/nextcloud-webdavbackup/issues/68)

## Context

Manifest version 1 (ADR-0008) included a per-user `files` array with stable IDs, ETags, SHA-256 hashes, sizes, and mtimes for every file in the user's tree.
Computing this inventory required a recursive tree walk that read every file's content for hashing. During a `PROPFIND Depth: 1` request, Sabre/DAV fetches
child properties including `getcontentlength` and `getetag`, which triggered the full inventory generation synchronously. On a test instance with 64 entries
this took ~39 seconds; on a production instance with >1 TiB it is not viable at all.

Two principles guided the resolution:

1. **No false information.** `Content-Length` and `ETag` must always reflect the actual payload. Placeholder values (e.g. `Content-Length: 0`) are not
   acceptable.
1. **No expensive unnecessary information.** The manifest must not contain data whose computation cost exceeds its value for backup clients.

## Decision

1. **Manifest version 2 contains only O(1) metadata** from the Nextcloud file cache. `Folder::getSize()` and `Folder::getMTime()` are single indexed database
   lookups against `oc_filecache`; they do not walk the tree or read file content.
1. **The per-user `files` array is removed entirely.** No detailed mode is offered. Backup clients verify integrity through ETags during file transfer (standard
   WebDAV/rclone behavior), not through manifest-embedded hashes.
1. **`totalFiles` is removed** from the app manifest. A recursive file count is not available in O(1) from the file cache and is not needed for incremental
   backup decisions.
1. **User manifest v2 fields:** `version`, `generated`, `user`, `totalBytes`, `lastModified`.
1. **App manifest v2 fields:** `version`, `generated`, `app`, `users`, `totalBytes`.
1. **Global manifest v2 fields:** `version`, `generated`, `apps`, `appCount` (unchanged from v1 except the version number).
1. **Encryption refusal is preserved.** When server-side encryption is enabled with per-user keys, app and user manifests are refused with 403
   `unsupported-encryption` because folder sizes then reflect ciphertext bytes. The global manifest remains readable. This check is now a single evaluation per
   request instead of a per-file check.
1. **`ManifestNode` is unchanged.** Because generation is now O(1), `getSize()` and `getETag()` may safely trigger it; the existing per-instance memoization
   keeps headers and body consistent within a request.

## Consequences

- PROPFIND response times are independent of the number and size of files in a user's tree. A performance test with a configurable synthetic dataset (default:
  1000 files à 4 KiB) verifies this on every supported Nextcloud major.
- Backup clients lose per-file SHA-256 hashes from the manifest. Integrity verification relies on ETags and post-transfer byte comparison, which is the standard
  WebDAV pattern.
- The manifest format change from v1 to v2 is a breaking change to the DAV contract. It happens before the first stable release (pre-alpha), so it is not a
  SemVer breaking change.
- The rclone full-cycle test no longer compares per-file SHA-256 from manifests; it compares canonical manifest JSON (excluding `generated`) and verifies file
  content by byte-level comparison.

## Alternatives considered

- **Cheap placeholder `getSize()`/`getETag()` (return 0 / hash of mtime):** Rejected because it returns false information about the resource, violating the
  correctness principle.
- **Detailed mode (`?detail=full`) for on-demand inventory:** Rejected because the feature is not needed; clients that need per-file hashes can compute them
  during the actual file transfer.
- **Cross-request manifest cache:** Rejected in ADR-0008; the O(1) approach makes caching unnecessary.
- **Keep `totalFiles` via recursive count:** Rejected because a recursive count is not O(1) and the information does not justify the cost.
