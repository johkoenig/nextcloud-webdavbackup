<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# ADR-0003: Backup accounts are token-like handles in the app config

- Status: accepted
- Date: 2026-12-21
- Issue: [#91](https://github.com/johkoenig/nextcloud-webdavbackup/issues/91) (account list model),
  [#33](https://github.com/johkoenig/nextcloud-webdavbackup/issues/33) (authorization model),
  [#22](https://github.com/johkoenig/nextcloud-webdavbackup/issues/22) (M1 umbrella)

## Context

The phase 1 spike authenticates a single handle plus password hash from the app config. This is a transitional solution. M1 initially ships a single backup
account; the account store is a list from the start, so further accounts with individual authorization scopes arrive post-M1 without a model change. Backup
accounts must not appear in the Nextcloud user list or share search, and no Nextcloud user lifecycle (deletion, reset, quota) may apply to them.

## Decision

Backup accounts are token-like handles stored as a list in the app config together with `OCP\Security\IHasher` password hashes; authentication checks the
presented credentials against every list entry. M1 ships with exactly one account, handle `backup` (lowercase); further accounts are added post-M1 without a
model change. No entries are created in the Nextcloud user backend. Secrets are generated server-side with `OCP\Security\ISecureRandom` and exposed only once
through the approved admin workflow; they are never logged. Account creation, removal, and password rotation fail closed: deleted accounts deny access, and
rotation invalidates the old secret. Authorization profiles default to full read access to all supported apps and all users and support deny-list scopes for
users, groups, and team folders; scope changes apply on the next request. The supported-app registry lists `files` and `groupfolders` for M1. The transitional
spike config keys are replaced by this model.

## Consequences

- Backup handles never appear in the Nextcloud user list or share search.
- No Nextcloud user lifecycle applies to backup accounts.
- The app config becomes the single authoritative store for account handles and hash material; backups of the app config must protect it accordingly.
- Additional accounts are appended to the existing list post-M1; the authentication and scope model does not change.

## Alternatives considered

Nextcloud user-backend accounts with an app-specific prefix were rejected: they appear in the user list and share search, inherit the user lifecycle, and
concentrate god-account risk in a real user credential.
