<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# WebDAV Backup

Nextcloud app (`webdavbackup`) that exposes a whole Nextcloud instance as one read-only WebDAV tree, so an external backup target (NAS with Cloud Sync or Hyper
Backup, rclone, ...) can pull full backups over WebDAV.

- Team folders and user home directories are exposed as read-only mounts.
- Calendars, tasks, and contacts will be exported as virtual `.ics` / `.vcf` files (planned for v2).
- Read-only by design: every write method is rejected with 403.
- Backup accounts are token-like handles stored in the app config (no user-backend entries). Basic Auth is validated against the app config via
  `OCP\Security\IHasher`, with optional per-account IP pinning (IP, CIDR, DynDNS), fail closed.

## Status

Pre-release skeleton (0.x, private repository). Not in the Nextcloud App Store yet.

## Usage

Install into `apps/` of a Nextcloud 34+ instance and enable the app, then create a backup account in the admin settings. Point your backup client at:

```text
https://<your-nextcloud>/apps/webdavbackup/dav/
```

Example pull with rclone:

```sh
rclone sync webdav: /backups/nextcloud --webdav-url https://<your-nextcloud>/apps/webdavbackup/dav/ --webdav-username <account> --webdav-password <password> --webdav-vendor owncloud
```

## Development

See [AGENTS.md](AGENTS.md). A reproducible local test instance with synthetic data only is provided under `build/test-instance/`.
