<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Roadmap

This roadmap links the four roadmap umbrella issues and their dependency order. Detailed status, sub-issues, and individual decisions are tracked natively on
GitHub and are deliberately not duplicated here.

## Umbrellas and dependency order

1. **Roadmap 1/4 — Stabilize the spike and establish the test pyramid** ([#19](https://github.com/johkoenig/nextcloud-webdavbackup/issues/19)): stabilize the
   phase 1 spike and establish the Nextcloud-aligned test architecture.
1. **Roadmap 2/4 — Curate documentation, roadmap and architecture decisions** ([#20](https://github.com/johkoenig/nextcloud-webdavbackup/issues/20)): curate the
   project material into public-ready documentation, this roadmap, the architecture overview, and the architecture decision records.
1. **Roadmap 3/4 — Publish the pre-alpha PoC and submit the CSR** ([#21](https://github.com/johkoenig/nextcloud-webdavbackup/issues/21)): build the private test
   infrastructure, verify the pre-alpha PoC, run the final pre-public audit, publish the repository with rulesets and a marked pre-release, activate CodeQL, and
   submit the app certificate CSR.
1. **Roadmap 4/4 — Complete M1 and private acceptance** ([#22](https://github.com/johkoenig/nextcloud-webdavbackup/issues/22)): implement the M1 account and
   authorization model, team folders, manifest, IP pinning, storage-level read-only enforcement, and the admin UI, then complete the M1 security suite and
   private acceptance.

The umbrellas are executed in order: roadmap 2 builds on roadmap 1, roadmap 3 builds on roadmaps 1 and 2, and roadmap 4 builds on the public PoC and CSR step of
roadmap 3. The private test infrastructure built under roadmap 3 is reused by the M1 acceptance in roadmap 4.

## Reading the status

- Each umbrella issue lists its sub-issues natively; their current status is visible there and in the issue list.
- Release history lives in [CHANGELOG.md](../CHANGELOG.md).
- Architecture decisions live in the [ADR directory](adr/).
- The implemented and planned behavior is separated in [docs/architecture.md](architecture.md).
