<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# Changelog

All notable changes to this project are documented in this file. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions
follow SemVer, and final release tags are `vX.Y.Z` on `main`.

## [Unreleased]

### Added

- Admin UI v1 for backup-account passwords: set/rotate, generate, and one-time display ([#91](https://github.com/johkoenig/nextcloud-webdavbackup/issues/91))
- Admin UI warning when the Nextcloud Windows-compatibility setting is disabled, with occ instructions ([#97](https://github.com/johkoenig/nextcloud-webdavbackup/issues/97))

### Changed

- CI aggregate gates enforce workflow membership and preserve sanitized admin UI test evidence ([#105](https://github.com/johkoenig/nextcloud-webdavbackup/issues/105))
- Backup accounts authenticate against the app-config account list ([#91](https://github.com/johkoenig/nextcloud-webdavbackup/issues/91))
- DAV tree moved below `/dav/`; the service root is reserved and unprefixed paths return 404 ([#84](https://github.com/johkoenig/nextcloud-webdavbackup/issues/84))
- Manifest v2 uses O(1) metadata from the file cache ([#68](https://github.com/johkoenig/nextcloud-webdavbackup/issues/68))

### Deprecated

### Removed

### Fixed

- Case-insensitive name collisions in the backup tree fail closed with HTTP 403 naming both colliding paths ([#96](https://github.com/johkoenig/nextcloud-webdavbackup/issues/96))
- Invalid exposed-home configuration returns a sanitized HTTP 500 ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))
- Unopenable file streams fail with a sanitized HTTP 500 DAV error ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))

### Security

- Prevent CI command injection through pull-request branch-name interpolation ([#151](https://github.com/johkoenig/nextcloud-webdavbackup/issues/151))
- Equalize backup-account hash verification for unknown handles ([#152](https://github.com/johkoenig/nextcloud-webdavbackup/issues/152))
- Enforce encryption policy for per-file DAV metadata ([#153](https://github.com/johkoenig/nextcloud-webdavbackup/issues/153))
- Return sanitized HTTP 500 responses for non-DAV exceptions ([#154](https://github.com/johkoenig/nextcloud-webdavbackup/issues/154))

## [0.1.0-alpha.1] - 2026-12-22

### Added

- Phase 1 read-only WebDAV endpoint with Basic Auth ([#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12))
- App-centric `files/<user-id>/data/` backup tree; old user-centric paths return 404 ([#60](https://github.com/johkoenig/nextcloud-webdavbackup/issues/60))
- On-demand global, per-app, and per-user JSON manifests ([#61](https://github.com/johkoenig/nextcloud-webdavbackup/issues/61))
- Read-only `OPTIONS` responses ([#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25))

### Changed

- Nextcloud 34/35 support window aligned with the tested boundaries ([#44](https://github.com/johkoenig/nextcloud-webdavbackup/pull/44))
- Implemented phase 1 separated from planned M1/M2 in the README and app manifest ([#26](https://github.com/johkoenig/nextcloud-webdavbackup/issues/26))

### Deprecated

### Removed

### Fixed

- Filenames with reserved URL characters remain intact through raw path forwarding ([#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25))
- Encoded and decoded path traversal now fails closed with 404 ([#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25))
- Range responses stop at the declared `Content-Length` ([#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25))
- All phase 1 WebDAV write methods return 403 after authentication ([#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12))
- Per-user encrypted content fails closed with 403 and an explicit header ([#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12))
- Basic Auth now reaches the app through `remote.php` instead of being rejected by core login ([#23](https://github.com/johkoenig/nextcloud-webdavbackup/issues/23))

### Security
