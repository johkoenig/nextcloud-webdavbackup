<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# ADR-0003: Backup accounts are token-like handles in the app config

- Status: accepted
- Date: 2026-12-21
- Issue: [#33](https://github.com/johkoenig/nextcloud-webdavbackup/issues/33) (implementation)

## Context

The phase 1 spike authenticates a single handle plus password hash from the app config. This is a transitional solution. M1 requires multiple backup accounts
with individual authorization scopes. Backup accounts must not appear in the Nextcloud user list or share search, and no Nextcloud user lifecycle (deletion,
reset, quota) may apply to them.

## Decision

M1 backup accounts are token-like handles stored in the app config together with `OCP\Security\IHasher` password hashes. No entries are created in the Nextcloud
user backend. Secrets are generated server-side with `OCP\Security\ISecureRandom` and exposed only once through the approved admin workflow; they are never
logged. Account creation, removal, and password rotation fail closed: deleted accounts deny access, and rotation invalidates the old secret. Authorization
profiles default to full access and support allow/deny scopes for users, groups, and team folders; scope changes apply on the next request. The transitional
spike config keys are replaced by this model.

## Consequences

- Backup handles never appear in the Nextcloud user list or share search.
- No Nextcloud user lifecycle applies to backup accounts.
- The app config becomes the single authoritative store for account handles and hash material; backups of the app config must protect it accordingly.

## Alternatives considered

Nextcloud user-backend accounts with an app-specific prefix were rejected: they appear in the user list and share search, inherit the user lifecycle, and
concentrate god-account risk in a real user credential.
