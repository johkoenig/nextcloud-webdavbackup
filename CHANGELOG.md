<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Changelog

All notable changes to this project are documented in this file. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions
follow SemVer, and release tags are `vX.Y.Z` on `main`.

## [Unreleased]

### Changed

- CI aggregate gate hardening ([#105](https://github.com/johkoenig/nextcloud-webdavbackup/issues/105)): added `tools/check_workflow_aggregate.py` with unit
  tests to structurally enforce that every workflow's aggregate job (`if: always()`) lists all other jobs in its `needs:`; added `tools/aggregate_eval.py` with
  unit tests as the shared, tested needs-result evaluator used by both workflow aggregates (previously inline Python); added a `workflow-aggregate` job to
  `ci.yml`. A suite omitted from an aggregate `needs` list can no longer produce a green merge gate.

- Backup account authentication now checks credentials against the app config account list (JSON list of handle + `IHasher` hash entries) instead of the
  transitional spike keys `basic_auth_handle` / `basic_auth_password_hash`; the spike keys are removed when a password is set through the admin UI
  ([#91](https://github.com/johkoenig/nextcloud-webdavbackup/issues/91))

- The DAV tree is now served below the `/dav/` prefix at `/remote.php/webdavbackup/dav/`; the service root `/remote.php/webdavbackup/` is reserved for future
  non-DAV endpoints and every unprefixed path returns 404 without exposing data ([#84](https://github.com/johkoenig/nextcloud-webdavbackup/issues/84))

- Manifest format bumped to version 2: per-user manifests now contain only O(1) metadata (`totalBytes`, `lastModified`) from the file cache instead of a
  recursive per-file inventory with SHA-256 hashes; app manifests drop `totalFiles`; generation no longer walks the tree or reads file content, so PROPFIND
  response times are independent of dataset size ([#68](https://github.com/johkoenig/nextcloud-webdavbackup/issues/68))

- Reworked the README start page to be human-facing: it now states the project goal (a simple backup of the data that matters most — files, contacts, calendars,
  and later app content like Kanban boards — with any WebDAV client or rclone), the target audience (small instances of up to about ten users, typically run by
  a single person in their spare time), and the manual recovery model, and it carries a prominent alpha-stage warning (not for production use; the first App
  Store release will take a while) with sparing emoji use ([#82](https://github.com/johkoenig/nextcloud-webdavbackup/issues/82))

- The pipeline is split into two workflows following the Engineering Guidelines main snapshot (EG-CI-09): `CI` (`.github/workflows/ci.yml`) runs the classic
  guideline and quality checks as small parallel jobs, and `Nextcloud` (`.github/workflows/nextcloud.yml`) builds and tests the NC instances (phpunit matrix on
  NC 34/35, master-key encryption test on NC 35, performance probes without encryption on NC 35, rclone full cycle on NC 34/35; instance suite job names are
  plain display labels per owner decision); each workflow is gated by one stable aggregate job (EG-CI-01, distinct names per workflow because required check
  contexts are job names without workflow prefix), Semgrep remains the blocking PHP SAST gate as its own job, and CodeQL stays on default setup with its checks
  pinned separately in the ruleset ([#8](https://github.com/johkoenig/nextcloud-webdavbackup/issues/8))

- The M1 roadmap is resliced for a faster MVP ([#22](https://github.com/johkoenig/nextcloud-webdavbackup/issues/22)): admin UI v1
  ([#91](https://github.com/johkoenig/nextcloud-webdavbackup/issues/91)) introduces the account list model with the single `backup` account (lowercase) and the
  password workflow; [#33](https://github.com/johkoenig/nextcloud-webdavbackup/issues/33) carries the authorization model with default full access and deny-list
  scopes for users, groups, and team folders; [#34](https://github.com/johkoenig/nextcloud-webdavbackup/issues/34) is narrowed to team folders; IP pinning moves
  to [#90](https://github.com/johkoenig/nextcloud-webdavbackup/issues/90) and the exclusion-list UI to
  [#92](https://github.com/johkoenig/nextcloud-webdavbackup/issues/92); ADR-0003 is amended accordingly

### Added

- Admin UI v1: admin settings page (vanilla JS, no build step) for the M1 backup account password workflow — set/rotate the password of the single `backup`
  account (min 16 characters, instance password policy honoured via `ValidatePasswordPolicyEvent`), generate 32-character passwords without `:` via
  `OCP\Security\ISecureRandom`, one-time secret display, only `OCP\Security\IHasher` hashes stored; replaces the transitional spike config keys
  `basic_auth_handle` / `basic_auth_password_hash` with the account list model from ADR-0003
  ([#91](https://github.com/johkoenig/nextcloud-webdavbackup/issues/91))
- Configurable performance measurement: `build/test-instance/generate-large-dataset.sh` creates a synthetic dataset (default: 1000 files à 4 KiB per user) and
  `build/test-instance/performance-test.sh` measures PROPFIND/GET/HEAD response times against configurable thresholds; both run via
  `RUN_PERF=1 ./regression-test.sh` ([#68](https://github.com/johkoenig/nextcloud-webdavbackup/issues/68))
- ADR-0009 documenting the manifest v2 format decision ([#68](https://github.com/johkoenig/nextcloud-webdavbackup/issues/68))
- ADR-0010 documenting the `/dav/` prefix and the reserved service root for future non-DAV endpoints
  ([#84](https://github.com/johkoenig/nextcloud-webdavbackup/issues/84))
- Pipeline checks adopted from the Engineering Guidelines main snapshot: explicit workflow job names (EG-CI-09), action pins (EG-SEC-14), workflow hygiene
  (EG-CI-03, EG-CI-06), and changelog structure (EG-DOC-08), plus the `issue.yaml` triage bot, the CI pull request metadata job, and `THIRD-PARTY-LICENSES.md`
  for the adopted MIT-licensed tools ([#8](https://github.com/johkoenig/nextcloud-webdavbackup/issues/8))

### Deprecated

### Removed

- The standalone `focused-verification.yml`, `full-cycle.yml`, and `issue-metadata.yml` workflows; their suites moved into `nextcloud.yml` and the CI pull
  request metadata job, and issue triage is now handled by the labeling `issue.yaml` bot ([#8](https://github.com/johkoenig/nextcloud-webdavbackup/issues/8))

### Fixed

### Security

## [0.1.0-alpha.1] - 2026-12-22

### Added

- Blocking CI quality gates per Engineering Guidelines v1.0.0 ([#3](https://github.com/johkoenig/nextcloud-webdavbackup/issues/3))
- Phase 1 spike: own read-only WebDAV endpoint with Basic Auth against the app config ([#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12))
- App-centric `files/<user-id>/data/` backup tree; old user-centric paths return 404 ([#60](https://github.com/johkoenig/nextcloud-webdavbackup/issues/60))
- On-demand global, per-app, and per-user JSON manifests with stable IDs, ETags, SHA-256 hashes, sizes, and mtimes
  ([#61](https://github.com/johkoenig/nextcloud-webdavbackup/issues/61))
- Blocking NC 34/35 full-cycle CI with digest-pinned instances and rclone SHA-256 plus unchanged-second-pull verification
  ([#15](https://github.com/johkoenig/nextcloud-webdavbackup/issues/15))
- Authors and copyright attribution in `AUTHORS.md`, referenced from the README and required by the repo contract
  ([#16](https://github.com/johkoenig/nextcloud-webdavbackup/issues/16))
- Read-only `OPTIONS` responses and real NC 34/35 security, rclone incrementality, special-character, and large-file Range acceptance coverage
  ([#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25))
- Roadmap, architecture overview, and ADRs for the account model, read-only enforcement, data scope, test architecture, and the pre-alpha publication and CSR
  sequence ([#27](https://github.com/johkoenig/nextcloud-webdavbackup/issues/27))
- Test pyramid and gate documentation with owning issues and verification commands, plus a threat model for the read-only backup endpoint
  ([#28](https://github.com/johkoenig/nextcloud-webdavbackup/issues/28))
- Executable guideline checks in CI: branch names (EG-GIT-12/EG-GIT-13), pull request issue references (EG-GIT-16), AI commit attribution (EG-GIT-21), and issue
  metadata (EG-GIT-17) via a new issue-metadata workflow; issue templates now set native types, and `.gitignore` excludes Python bytecode, tool caches, and
  virtual environments ([#43](https://github.com/johkoenig/nextcloud-webdavbackup/issues/43))

### Changed

- Defined the general project working rules and aligned the documented and manifest Nextcloud support window with the tested NC 34/35 boundaries
  ([`1ba3c66`](https://github.com/johkoenig/nextcloud-webdavbackup/commit/1ba3c661bc3f8c0c2775c9d20dca6730b29bd1f397b816fdb0b8be1c50ba07b2))
- Separated the implemented phase 1 spike from planned M1/M2 functionality in the README and the app manifest description
  ([#26](https://github.com/johkoenig/nextcloud-webdavbackup/issues/26))
- Real-HTTP transfer identity is verified by byte-level comparison (`cmp`) instead of shell command substitution, and the testing strategy documents EG-TST-07
  to EG-TST-10 conformance ([#43](https://github.com/johkoenig/nextcloud-webdavbackup/issues/43))
- Process documentation and the pull request template are aligned with Engineering Guidelines v1.3.0: exact-revision CI evidence (EG-CI-07/EG-CI-08), failure
  classification and not-run evidence (EG-TST-09/EG-TST-10), review preventive artifacts and final-diff review (EG-REV-13/EG-REV-14), the single-maintainer
  acceptance path (EG-REV-01/EG-GIT-19), privacy-safe diagnostics (EG-COD-08/EG-PRV-10), and issue metadata conventions (EG-GIT-17)
  ([#43](https://github.com/johkoenig/nextcloud-webdavbackup/issues/43))
- Engineering Guidelines pin bumped from v1.0.0 to v1.3.0 in `.guidelines-version`; AGENTS.md, CONTRIBUTING.md, and the pull request template now reference the
  pin file instead of restating the version, `tools/check_guidelines_pin.py` enforces that single-source invariant in CI, and a weekly guidelines-watch workflow
  opens an issue when a newer stable release exists upstream ([#43](https://github.com/johkoenig/nextcloud-webdavbackup/issues/43))
- Removed stale private-repository references now that the repository is public: README status, the AGENTS.md branching rule (now documenting the active ruleset
  protection), the CI CodeQL comment, and the local Docker harness docs; the GITHUB_TOKEN mechanism is removed from the local Docker harness (the public
  repository clones anonymously), and ADR-0007 records its execution status with the publication sequence referenced from #30
  ([#30](https://github.com/johkoenig/nextcloud-webdavbackup/issues/30))

### Fixed

- Filenames with reserved URL characters now remain intact because the endpoint forwards the raw request path to Sabre
  ([#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25))
- Encoded and decoded path traversal now fails closed with 404 instead of an uncaught HTTP 500
  ([#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25))
- Range responses now stop at the declared `Content-Length` instead of emitting bytes beyond the requested range; large bodies remain chunked
  ([#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25))
- All phase 1 WebDAV write methods now consistently return 403 after authentication ([#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12))
- Per-user encrypted content now fails closed with 403 and an explicit header instead of HTTP 500; long-term recovery is tracked in
  [#41](https://github.com/johkoenig/nextcloud-webdavbackup/issues/41) ([#12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12))
- Valid Basic Auth credentials received HTTP 401 on the DAV endpoint: Nextcloud core's login handling rejected the app-specific credentials before routing. The
  endpoint now runs through the `remote.php` entry point at `/remote.php/webdavbackup/`, which skips the core login handling
  ([#23](https://github.com/johkoenig/nextcloud-webdavbackup/issues/23))
