<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# ADR-0006: Layered test architecture with real-HTTP verification on every supported major

- Status: accepted
- Date: 2026-12-21
- Issue: [#24](https://github.com/johkoenig/nextcloud-webdavbackup/issues/24) (suite alignment),
  [#15](https://github.com/johkoenig/nextcloud-webdavbackup/issues/15) (full cycle), [#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25)
  (security and rclone acceptance), [#28](https://github.com/johkoenig/nextcloud-webdavbackup/issues/28) (documentation)
- Addendum: [ADR-0006 Addendum 1](0006-test-architecture-addendum-1.md) (admin settings and exact-revision acceptance layers)

## Context

The endpoint reads complete user homes, so routing, authentication, encryption, and data-path behavior cannot be verified by unit tests alone. Testing must
never touch a production system, and all test data must be synthetic.

## Decision

Testing is layered: unit tests, integration tests against a real server checkout, focused real-HTTP verification of the exact app revision, a blocking
full-cycle workflow on every supported Nextcloud major that installs the app and pulls with rclone including SHA-256 and unchanged-second-pull verification, a
security and rclone acceptance layer, and private acceptance on reproducible private infrastructure. All test data is synthetic; no production system is used
for testing; production consumes released artifacts only. The authoritative suite structure and test-to-issue coverage mapping live in
[docs/testing-strategy.md](../testing-strategy.md), which this ADR does not duplicate.

## Consequences

- Every routing, authentication, encryption, or data-path change requires green real-HTTP verification on Nextcloud 34 and 35 before merge.
- Version matrix legs are required and fail-fast is disabled.
- Logs and diagnostics are sanitized; passwords, hashes, cookies, and tokens never appear in them.

## Alternatives considered

Unit-tests-only verification was rejected for routing, authentication, encryption, and data-path changes. Testing against a production system was rejected: all
verification runs on reproducible instances with synthetic data.
