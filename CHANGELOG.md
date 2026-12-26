<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# Changelog

All notable changes to this project are documented in this file. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions
follow SemVer, and release tags are `vX.Y.Z` on `main`.

## [Unreleased]

### Added

- Shared `known_unfixed.py` state validation for EG-SEC-32: strict schema, ecosystem+id+package+version matching, stale detection, GitHub issue verification,
  and fail-closed fix-availability tri-state for both pip and Composer audit gates ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))
- EG Block-B2 supply-chain gates: pinned installs and Docker digests (EG-COD-21), license completeness (EG-LAW-21), and pip/Composer audits with known-unfixed
  state (EG-SEC-32) ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))
- EG Block-B1 gates: strict typing (EG-COD-20, mypy --strict) and Python coverage floor (EG-COD-51, coverage.py) for the pipeline tools
  ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))
- EG Block-A gates for PHP/Python structure, types, exceptions, documentation, links, authors, secrets, and authorship
  ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))
- Admin UI v1 for the backup account password workflow (set/rotate, generate, one-time display, `IHasher` hashes)
  ([#91](https://github.com/johkoenig/nextcloud-webdavbackup/issues/91))
- Configurable performance measurement with synthetic large datasets ([#68](https://github.com/johkoenig/nextcloud-webdavbackup/issues/68))
- ADR-0009 (manifest v2) and ADR-0010 (`/dav/` prefix, reserved service root) ([#68](https://github.com/johkoenig/nextcloud-webdavbackup/issues/68),
  [#84](https://github.com/johkoenig/nextcloud-webdavbackup/issues/84))
- Pipeline checks adopted from the Engineering Guidelines: job names, action pins, workflow hygiene, changelog structure, issue triage bot
  ([#8](https://github.com/johkoenig/nextcloud-webdavbackup/issues/8))

### Changed

- Composer audit gate replaced with the state-aware `check_composer_audit.py` (EG-SEC-32): evaluates advisories against `known-unfixed.json` and re-evaluates
  fix availability on every run instead of blocking on any advisory ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))
- Layered manifest/domain architecture with a shared application ID and strict exposed-home configuration
  ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))
- SPDX provenance differentiated: verbatim EG copies keep MIT/EG attribution; own and adapted files use AGPL/WebDAV Backup contributors
  ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))
- All EG-rule checks consolidated and rule-code anchored in `eg.yml`; non-blocking utilities carry no rule-check names, with CodeQL default setup as a temporary
  owner-approved deviation ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))
- CI aggregate gate hardening: structural aggregate-contract check and shared tested needs-result evaluator
  ([#105](https://github.com/johkoenig/nextcloud-webdavbackup/issues/105))
- Backup account authentication checks credentials against the app config account list instead of transitional spike keys
  ([#91](https://github.com/johkoenig/nextcloud-webdavbackup/issues/91))
- DAV tree served below `/dav/`; the service root is reserved and unprefixed paths return 404
  ([#84](https://github.com/johkoenig/nextcloud-webdavbackup/issues/84))
- Manifest format v2 with O(1) metadata from the file cache; PROPFIND response times independent of dataset size
  ([#68](https://github.com/johkoenig/nextcloud-webdavbackup/issues/68))
- README start page reworked to be human-facing with a prominent alpha-stage warning ([#82](https://github.com/johkoenig/nextcloud-webdavbackup/issues/82))
- Pipeline split into `CI` and `Nextcloud` workflows, each gated by one stable aggregate job
  ([#8](https://github.com/johkoenig/nextcloud-webdavbackup/issues/8))
- M1 roadmap resliced for a faster MVP; IP pinning and exclusion-list UI moved to follow-up issues
  ([#22](https://github.com/johkoenig/nextcloud-webdavbackup/issues/22))
- Engineering Guidelines v2.0.0 adopted: `.eg.yaml` pin with eg-config gate, template tool layout, rule-ID remap
  ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))

### Deprecated

### Removed

- Standalone `focused-verification.yml`, `full-cycle.yml`, and `issue-metadata.yml` workflows; suites moved into `nextcloud.yml` and CI
  ([#8](https://github.com/johkoenig/nextcloud-webdavbackup/issues/8))
- `.guidelines-version` and the legacy pin check; replaced by `.eg.yaml` with the eg-config gate
  ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))

### Fixed

- Supply-chain gate fail-open fixes (second pass): constraint full-match, Docker comment stripping, exit-1/zero-findings, strict JSON shape, issue verification
  hardening, state validation before SKIP ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))
- Supply-chain gate fail-open fixes: Docker quoted-key/sequence forms, structured license evidence, scanner exit codes, fix-availability tri-state,
  known-unfixed schema and issue verification ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))
- EG workflow: removed `labeled`/`unlabeled` PR triggers (duplicate runs per SHA); `pr-metadata` waits 30 s on `opened`, then re-fetches labels via the GitHub
  API ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))
- Invalid exposed-home configuration returns a sanitized HTTP 500 instead of an incomplete backup tree
  ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))
- Unopenable Nextcloud file streams fail with a specific, sanitized HTTP 500 DAV error ([#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95))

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
