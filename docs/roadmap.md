<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Roadmap

This roadmap links the four roadmap umbrella issues and their dependency order. Detailed status, sub-issues, and individual decisions are tracked natively on
GitHub and are deliberately not duplicated here.

## Release 0.1.0: umbrellas and dependency order

All four umbrellas below are assigned to release 0.1.0. Their dependency order and acceptance criteria remain unchanged.

1. **Roadmap 1/4 — Stabilize the spike and establish the test pyramid** ([#19](https://github.com/johkoenig/nextcloud-webdavbackup/issues/19)): stabilize the
   phase 1 spike and establish the Nextcloud-aligned test architecture.
1. **Roadmap 2/4 — Curate documentation, roadmap and architecture decisions** ([#20](https://github.com/johkoenig/nextcloud-webdavbackup/issues/20)): curate the
   project material into public-ready documentation, this roadmap, the architecture overview, and the architecture decision records.
1. **Roadmap 3/4 — Publish the pre-alpha PoC and submit the CSR** ([#21](https://github.com/johkoenig/nextcloud-webdavbackup/issues/21)): build the private test
   infrastructure, verify the pre-alpha PoC, run the final pre-public audit, publish the repository with rulesets and a marked pre-release, activate CodeQL, and
   submit the app certificate CSR.
1. **Roadmap 4/4 — Complete M1 and private acceptance** ([#22](https://github.com/johkoenig/nextcloud-webdavbackup/issues/22)): implement the M1 account and
   authorization model, team folders, IP pinning, storage-level read-only enforcement, and the admin UI, then complete the M1 security suite and private
   acceptance.

The umbrellas are executed in order: roadmap 2 builds on roadmap 1, roadmap 3 builds on roadmaps 1 and 2, and roadmap 4 builds on the public PoC and CSR step of
roadmap 3. The private test infrastructure built under roadmap 3 is reused by the M1 acceptance in roadmap 4.

## Post-0.1.0 backlog — unscheduled

The following quality topics are deliberately not individual issues yet and are not acceptance criteria for release 0.1.0. They do not defer or replace existing
issues. Before planning the next release, re-triage this list and promote selected topics to focused issues with owners and acceptance criteria; promote
security-relevant topics earlier if the risk changes.

| Topic | Quality risk | Later verification |
|---|---|---|
| Restore runbook and demonstration | Manual recovery is documented only as a principle, not as a verified procedure | Restore into a fresh Nextcloud with checksum, structure, and negative-control checks |
| Consistency during active backups | Live files can change while content and metadata are read | Concurrent modify, truncate, rename, and delete tests with a defined consistency response |
| CI and supply-chain hardening | New secrets and script/workflow defects can escape the current gates | Pinned secret scanning with negative controls, ShellCheck, and actionlint |
| Support and interoperability matrix | Declared PHP and client support exceeds the tested matrix; only SQLite is covered | Test the supported PHP, database, and WebDAV-client matrix or narrow the documented support |
| Scale and soak verification | Current performance evidence is limited in dataset size and duration | Representative datasets with memory, concurrency, and soak measurements |
| Admin UI accessibility | Basic labels and roles exist, but no accessibility acceptance is defined | Keyboard, screen-reader, focus, and contrast checks |
| Secret lifecycle | Cache behavior for one-time secrets and credential audit history are unspecified | Verify cache headers and audit set/rotate/generate events without recording secrets |
| Path normalization | NFC/NFD and additional platform-specific filename variants remain outside [#96](https://github.com/johkoenig/nextcloud-webdavbackup/issues/96) and [#97](https://github.com/johkoenig/nextcloud-webdavbackup/issues/97) | Extend collision detection and interoperability fixtures |
| Rate limiting and anomaly detection | Brute-force and abusive pull load are accepted deferred risks | Implement and test the limits derived from the [threat model](threat-model.md) |

## Reading the status

- Each umbrella issue lists its sub-issues natively; their current status is visible there and in the issue list.
- Release history lives in [CHANGELOG.md](../CHANGELOG.md).
- Architecture decisions live in the [ADR directory](adr/).
- The implemented and planned behavior is separated in [docs/architecture.md](architecture.md).
