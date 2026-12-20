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

### Spike endpoint (phase 1)

The app currently exposes a spike-stage WebDAV endpoint at `/apps/webdavbackup/dav/` ([#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12)). It
serves the configured user homes read-only (all write methods return 403) and requires Basic Auth against the app config. Configure it on a test instance with:

```sh
occ config:app:set webdavbackup basic_auth_handle --value="<handle>"
occ config:app:set webdavbackup basic_auth_password_hash --value="<password-hash>"
occ config:app:set webdavbackup exposed_home_users --value='["<user-one>", "<user-two>"]'
```

The password hash must be produced with the server's `OCP\Security\IHasher`; only the hash is stored, never the password. Deleted or disabled users are skipped
(fail closed). This spike configuration is replaced by the M1 account model with token-like handles.

## Authors

See [AUTHORS.md](AUTHORS.md) for contributors and copyright attribution.
