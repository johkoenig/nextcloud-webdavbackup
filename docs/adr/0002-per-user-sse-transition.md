<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# ADR-0002: Per-user SSE content is unsupported in phase 1

- Status: accepted
- Date: 2026-12-21
- Issue: [#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12)
- Follow-up: [#41](https://github.com/johkoenig/nextcloud-webdavbackup/issues/41)

## Context

Phase 1 measurements on NC 34 and NC 35 show that master-key content can be streamed byte-identically through the backup endpoint. Content protected by per-user
keys fails with `DecryptionFailedException` while the response stream is read. The backup account is not a Nextcloud user and has no user private key. The
public files API does not provide a portable raw read that bypasses the encryption wrapper.

## Decision

Unencrypted content and content that can be decrypted with an enabled master key remain readable. Encrypted content without an enabled master key fails closed
with HTTP 403 and `X-WebDAV-Backup-Status: unsupported-encryption`. Phase 1 does not deliver ciphertext as a substitute for plaintext.

Issue #41 owns the long-term recovery design, including a possible recovery-key model or a raw archive with a complete restore format.

## Consequences

- Per-user encrypted files can appear in metadata listings, but their content is not part of a usable phase 1 content backup.
- Clients must treat the 403 response as an incomplete backup and must not interpret it as a successful file transfer.
- No private keys, recovery secrets, or ciphertext are exposed as a supposed recovery solution.
- Raw reads through private storage APIs or direct filesystem access are outside this decision and require a separate architecture review.

## Alternatives considered

Delivering ciphertext was rejected for the transition because the public API offers no portable raw read and clients could mistake it for a usable backup.
Implementing recovery-key support was deferred to #41 because it changes the account and key architecture rather than only the phase 1 error handling.
