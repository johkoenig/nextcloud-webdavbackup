<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# ADR-0006 Addendum 1: Admin settings and exact-revision acceptance layers

- Status: accepted
- Date: 2027-01-02
- Issue: [#104](https://github.com/johkoenig/nextcloud-webdavbackup/issues/104) (umbrella),
  [#110](https://github.com/johkoenig/nextcloud-webdavbackup/issues/110), with implementation siblings
  [#105](https://github.com/johkoenig/nextcloud-webdavbackup/issues/105) through [#109](https://github.com/johkoenig/nextcloud-webdavbackup/issues/109)

## Context

ADR-0006 established layered testing before the Vue/Vite admin UI, the real-HTTP settings API, Playwright, and the shared exact-revision installer were
implemented. The focused encryption regression job remains NC 35 with master keys only; the full-cycle layer covers NC 34 and NC 35.

## Decision

The accepted layered architecture explicitly includes:

- the real-HTTP settings API on NC 34 and NC 35 through `settings-api-test.py` and the `settings-api` jobs;
- the admin UI Playwright suite on NC 34 and NC 35 through `tests/E2E/` and the `ui-e2e` jobs, with `--repeat-each=2` in CI;
- the shared exact-revision installer for the DAV, full-cycle, settings-API, and admin-UI provisioning paths, with `app-readiness.sh` used by the settings-API
  and admin-UI jobs;

The focused encryption regression layer remains NC 35 with master keys; NC 34/35 coverage is provided by the full-cycle layer. The `encryption-test`,
`full-cycle`, `settings-api`, and `ui-e2e` jobs explicitly use the exact pull-request head or push SHA for the app; the `phpunit` job uses the event checkout
ref (the pull-request merge ref on `pull_request` events). Compose-based jobs also use the pinned harness, and every job uses synthetic reset and sanitized
diagnostics; Playwright artifacts are sanitized before upload. [docs/testing-strategy.md](../testing-strategy.md) remains the authoritative suite and
issue-to-test map.

## Consequences

- Every routing, authentication, encryption, or data-path change requires green real-HTTP verification on NC 34 and NC 35 before merge, using the suite that
  owns the changed surface. The focused encryption regression remains NC 35 master-key-only unless a new ADR changes that decision.
- Private acceptance on reproducible private infrastructure remains planned in #35 and is not replaced by the public suites.
- No new test framework is introduced by this addendum.

## Alternatives considered

Cypress, duplicate Playwright DAV coverage, unchanged `local-docker` CI, immediate `@nextcloud/e2e-test-server` adoption, component and visual tests, and
sharding are rejected or deferred as recorded in [docs/testing-strategy.md](../testing-strategy.md#rejected-alternatives).
