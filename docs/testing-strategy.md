<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Testing Strategy

This document records the chosen patterns for unit and integration testing, and the rejected alternatives, as required by the documentation umbrella (see
[#24](https://github.com/johkoenig/nextcloud-webdavbackup/issues/24)).

## Chosen patterns

The test structure follows the public patterns from [nextcloud/app-tutorial](https://github.com/nextcloud/app-tutorial),
[nextcloud/calendar](https://github.com/nextcloud/calendar), and [nextcloud/groupfolders](https://github.com/nextcloud/groupfolders).

### Separate unit and integration suites

- **Composer scripts**: `composer run test:unit` and `composer run test:integration` (pattern from app-tutorial and calendar).
- **PHPUnit configurations**: `tests/phpunit.unit.xml` and `tests/phpunit.integration.xml` (pattern from app-tutorial).
- **Test directories**: `tests/Unit/` for unit tests, `tests/Integration/` for integration tests.

### Unit tests

- Bootstrap: `tests/bootstrap.php` provides minimal stand-ins for server-internal classes (`OC`, `OC\Hooks\Emitter`) that are not part of the public
  `nextcloud/ocp` package. Faking stays at the I/O boundary (EG-TST-01); the class under test is never faked.
- No server checkout required. Runs fast on any machine with `composer install`.

### Integration tests

- Bootstrap: `tests/integration-bootstrap.php` requires the checked-out server's own test bootstrap (`<server>/tests/bootstrap.php`), providing the real
  OCP/server environment: database, app container, server container (pattern from app-tutorial, calendar, groupfolders).
- The app must be checked out under `<server>/apps/webdavbackup` so the relative path to the server bootstrap resolves.
- Integration tests exercise real `OCP\Server` services (e.g. `IAppConfig`, `IHasher`, `IAppManager`) rather than faked functionality.
- CI checks out `nextcloud/server` for the supported stable branches (stable34, stable35), places this app under `apps/webdavbackup`, installs with SQLite, and
  enables the app with `occ app:enable` (pattern from app-tutorial and calendar).

### CI version matrix

- The `phpunit` job in `.github/workflows/nextcloud.yml` (workflow `Nextcloud`) runs unit and integration suites on NC 34 (stable34) and NC 35 (stable35) for
  pull requests and pushes to `main`.
- Actions are pinned to full commit SHAs (EG-RPD-03).
- `fail-fast: false` for the version matrix so one leg's failure does not cancel the others.
- Fast quality gates (lint, Psalm, Semgrep, Composer audit, coverage floor) stay in the `php-quality` and `semgrep` jobs of the `CI` workflow, separate from the
  slower instance suites in the `Nextcloud` workflow.
- The job fails explicitly when neither `test:unit` nor `test:integration` scripts are defined in `composer.json`.
- Sanitized Nextcloud logs are printed on failure (passwords, tokens, secrets, and keys are redacted).

### Coverage floor

- The existing 80% coverage floor (EG-TST-05) remains enforced in the `php-quality` job of the `CI` workflow via `tools/check-coverage-floor.php` against the
  unit test coverage report.

### Guideline conformance (EG-TST-07 to EG-TST-10)

- **EG-TST-07 (real protocol tests):** the `encryption-test`, `performance`, and `full-cycle` jobs in `.github/workflows/nextcloud.yml` execute the exact
  proposed app revision with the pinned Compose harness for every pull request and every push to `main`: the encryption test runs master-key mode on the highest
  supported major (35), the performance job is the only suite without encryption (also on 35), and the full cycle covers NC 34 and 35 with master keys. Per-user
  encryption coverage is tracked in a follow-up issue. Both revisions are recorded in the job summary. Unit tests and static CI are never claimed as
  substitutes, and issue acceptance criteria name the CI evidence when local execution is unavailable.
- **EG-TST-08 (assertion rigor):** statuses are asserted exactly via `assert_status`, and `assert_no_server_error` rejects every 5xx response. Complete resource
  sets are compared (exact PROPFIND child sets and full source/destination inventories). Data transfers are verified by byte-level comparison (`cmp` in
  `assert_byte_identity`); shell command substitution is never used to establish byte identity. `run_negative_controls` proves that wrong statuses, extra
  resources, and altered bytes fail.
- **EG-TST-09 (failure classification):** before changing product code, tests, or the verification method, every failure is classified as a product defect (fix
  the product code with a regression test), a test defect (fix the test or fixture), a harness or methodology defect (fix the pinned harness or verification
  method), or a pre-existing/environmental failure (a comparable base-branch run with the same pinned tooling reproduces it). A test is never weakened merely to
  make a run green.
- **EG-TST-10 (not-run evidence):** skipped, unavailable, or unexecuted checks are reported as not run, naming the affected check and the reason. Unrelated
  successful checks never replace missing evidence.

### E2E tests (Playwright) for graphical user interfaces

- **Mandatory for UI changes:** Any change to graphical user interfaces (admin panels, settings pages, frontend components) requires Playwright E2E
  tests. Unit and integration tests alone are never sufficient for UI changes.
- **Full flow coverage:** E2E tests exercise the complete flow: browser → frontend JavaScript → API → backend. This catches integration bugs that
  unit tests miss (e.g. incorrect API URL generation in frontend code).
- **Test structure:** E2E tests live in `tests/E2E/` and use Playwright. They run against a real Nextcloud instance (Docker Compose test instance or
  CI-provisioned instance).
- **Coverage:** E2E tests cover user workflows: page load, API calls, form submissions, secret display, error handling.
- **Synthetic data only:** All E2E tests use synthetic credentials and data. No real secrets or personal data.

### Test-to-issue coverage map

- [Issue #12](https://github.com/johkoenig/nextcloud-webdavbackup/issues/12): `tests/Unit/Dav/DavEndpointTest.php` covers authentication, read-only methods,
  home listing, GET, and SSE refusal. The real-HTTP suites (encryption test and full cycle) cover the same spike contract with master keys; per-user keys are
  tracked in a follow-up issue. Private-infrastructure repetition remains tracked by #29 and is not claimed here.
- [Issue #15](https://github.com/johkoenig/nextcloud-webdavbackup/issues/15): the `full-cycle` job in `.github/workflows/nextcloud.yml` runs the exact app
  revision with the pinned Compose harness on NC 34/35. It installs the app, pulls with pinned rclone, verifies SHA-256 manifests and an unchanged second pull,
  records both revisions, sanitizes diagnostics, and always tears down the instance.
- [Issue #23](https://github.com/johkoenig/nextcloud-webdavbackup/issues/23): the `encryption-test` job in `.github/workflows/nextcloud.yml` verifies the
  `remote.php` endpoint, direct-entry refusal, and removed app routes on NC 35 with master-key encryption; per-user mode is tracked in a follow-up issue.
- [Issue #25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25): unit tests cover OPTIONS, HEAD, Range headers, Content-Length-limited emission,
  and encoded/decoded traversal. Real-HTTP tests cover authentication, every phase 1 write method, exact home sets, disabled/deleted users, trash/version
  exclusion, and exact Range bytes. Full Cycle additionally covers empty directories, Unicode and reserved-character names, extra-file/directory negative
  controls, zero-change and single-file modification pulls, and a 32 MiB streamed GET with HEAD and Range checks.
- [Issue #60](https://github.com/johkoenig/nextcloud-webdavbackup/issues/60): unit tests cover the `files` app, per-app user listing, and per-user `data`
  collection. Real-HTTP and rclone tests use `files/<user-id>/data/`, reject old user-centric paths, and repeat traversal checks at the new depth.
- [Issue #61](https://github.com/johkoenig/nextcloud-webdavbackup/issues/61): generator and node tests cover global/app/user JSON schemas, payload consistency,
  and encryption refusal. Real-HTTP tests compare every manifest with the source inventory and verify GET, HEAD, PROPFIND, and write refusal. The original v1
  format with per-file SHA-256 inventory was replaced by v2 O(1) metadata in #68.
- [Issue #62](https://github.com/johkoenig/nextcloud-webdavbackup/issues/62) and [#63](https://github.com/johkoenig/nextcloud-webdavbackup/issues/63): unit and
  real-HTTP tests verify exact root/app/user child sets including manifests, old-path and traversal negative controls, and per-user encryption refusals. Full
  Cycle includes all five manifests in the initial pull, compares their JSON semantically while ignoring only `generated`, proves a zero-byte unchanged
  user-data pull with on-demand manifests excluded, and verifies one modified user file plus refreshed manifests.
- [Issue #68](https://github.com/johkoenig/nextcloud-webdavbackup/issues/68): unit tests cover the v2 O(1) manifest schemas (totalBytes, lastModified, no
  per-file inventory). Real-HTTP tests validate v2 schema and source totals. `build/test-instance/generate-large-dataset.sh` creates a configurable synthetic
  dataset (default: 1000 files à 4 KiB) and `build/test-instance/performance-test.sh` measures PROPFIND/GET/HEAD response times against configurable thresholds
  (`RUN_PERF=1 ./regression-test.sh`). ADR-0009 records the format decision.
- [Issue #84](https://github.com/johkoenig/nextcloud-webdavbackup/issues/84): `tests/Unit/Routing/ServiceRouterTest.php` covers the `/dav/` prefix split, the
  reserved service root, and encoded lookalike segments; `tests/Unit/Dav/DavEndpointTest.php` and `tests/Unit/Dav/DavServerFactoryTest.php` run against the
  prefixed base URI. Real-HTTP tests probe the DAV tree below `/dav/` and verify that every unprefixed service-root path returns 404 without data (with and
  without credentials, including writes and encoded traversal), that traversal against `/dav/../` returns 404, and that write methods on DAV paths keep
  returning 403. ADR-0010 records the namespace decision.
- [Issue #91](https://github.com/johkoenig/nextcloud-webdavbackup/issues/91): `tests/Unit/Account/` covers the account list model (`BackupAccountListTest`,
  `BackupAccountTest`), password policy (`PasswordPolicyTest`: minimum length 16, instance policy event honoured), and password generation
  (`PasswordGeneratorTest`: 32 characters, no `:` in the alphabet). `tests/Unit/Auth/BackupAccountAuthTest.php` covers credential verification against the
  account list (wrong handle, wrong password, empty list, invalid JSON all fail closed). `tests/Unit/Controller/SettingsControllerTest.php` covers the admin API
  endpoints (status, set password with policy rejection, generate password). `tests/Unit/Settings/` covers the admin section and settings form.
  `tests/Integration/Account/BackupAccountListIntegrationTest.php` and `tests/Integration/Auth/BackupAccountAuthIntegrationTest.php` exercise the real
  `IAppConfig` and `IHasher` services including password rotation invalidating the old secret. The admin-UI Playwright E2E suite is planned and not yet
  implemented; no coverage is claimed for it.

Every matrix uses `fail-fast: false`; the exact app and harness revisions and sanitized measurements are recorded in the job summary. Later M1 account,
permission, and IP-pinning behavior and the admin-UI Playwright suite are not implemented, so no coverage is claimed for them. Each later M1 security feature
requires its adversarial automated test before its own merge.

## Test pyramid and gate ownership

Every gate and acceptance layer has an owning issue and a current verification command. Workflow names refer to `.github/workflows/`; local commands run from
the repository root unless noted.

- **PHP quality gates** (CI / `EG-CI-02: PHP quality gates pass`, `EG-SEC-04: Semgrep PHP SAST gate is green`): composer validate, lockfile install, PHP lint,
  info.xml check, Psalm, unit tests with the 80% coverage floor, composer audit, Semgrep SAST. Owning issues:
  [#3](https://github.com/johkoenig/nextcloud-webdavbackup/issues/3), [#4](https://github.com/johkoenig/nextcloud-webdavbackup/issues/4),
  [#6](https://github.com/johkoenig/nextcloud-webdavbackup/issues/6). Verification: `composer run lint`, `composer run psalm`, `composer run test:unit`,
  `composer run test:coverage:floor`, `composer audit`.
- **Unit and integration suites on NC 34 and NC 35** (Nextcloud / `phpunit NC stable34`, `phpunit NC stable35`). Owning issue:
  [#24](https://github.com/johkoenig/nextcloud-webdavbackup/issues/24). Verification: `composer run test:unit`, `composer run test:integration` (integration
  requires a server checkout with the app under `apps/webdavbackup`).
- **Repository contract** (CI / `EG-CI-04: required repository files are present`, `EG-LIC-04: SPDX headers are present`, `EG-MKD-01` markdown jobs,
  `EG-GIT-01: commit messages are conventional`): required files, SPDX headers, markdownlint, mdformat, commit messages. Owning issues:
  [#5](https://github.com/johkoenig/nextcloud-webdavbackup/issues/5), [#7](https://github.com/johkoenig/nextcloud-webdavbackup/issues/7). Verification:
  `tools/check-spdx-headers.sh`, `tools/lint-commit-messages.sh <rev-range>`, `markdownlint-cli2`, `mdformat --check`.
- **Focused real-HTTP verification** of the exact app revision with master-key encryption on NC 35 (Nextcloud / `verify NC 35 encryption=master`). Owning issue:
  [#23](https://github.com/johkoenig/nextcloud-webdavbackup/issues/23). Verification: `cd build/test-instance && ./regression-test.sh` (encryption modes per
  [build/test-instance/README.md](../build/test-instance/README.md)).
- **Performance probes** without encryption on NC 35 (Nextcloud / `performance NC 35 no encryption`). Owning issue:
  [#68](https://github.com/johkoenig/nextcloud-webdavbackup/issues/68). Verification: `./performance-test.sh <project> <compose-file> <port>` from
  `build/test-instance/` (dataset and thresholds via the `NC_PERF_*` variables documented there).
- **Full-cycle pull verification** on NC 34/35 with pinned rclone (Nextcloud / `full cycle NC 34`, `full cycle NC 35`). Owning issues:
  [#15](https://github.com/johkoenig/nextcloud-webdavbackup/issues/15), [#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25). Verification:
  `RUN_RCLONE=1 ./regression-test.sh ... master` and `NC_LARGE_FILE_BYTES=33554432 ./regression-test.sh ... master` from `build/test-instance/`.
- **Private acceptance** on reproducible private infrastructure (planned, no public workflow yet). Owning issues:
  [#29](https://github.com/johkoenig/nextcloud-webdavbackup/issues/29) and [#35](https://github.com/johkoenig/nextcloud-webdavbackup/issues/35). Verification:
  planned; the environment must be reproducible from synthetic inputs and pin the tested app revision. The local Docker deployment tooling completed in #32
  (single container, SQLite, synthetic data) is documented in [build/test-instance/README.md](../build/test-instance/README.md#local-docker-deployment); the
  private acceptance run itself is still planned.
- **Pre-public audit** before any visibility change (planned, no CI gate). Owning issue: [#14](https://github.com/johkoenig/nextcloud-webdavbackup/issues/14).
  Verification: planned; audit evidence must be reproducible before the repository becomes public.

## Synthetic data rules

- All fixtures, accounts, and files in tests and test instances are synthetic; no real user data, real instance names, or production systems are used, and
  production consumes released artifacts only.
- The local test instance writes its fixtures through each synthetic user's real WebDAV endpoint; see
  [build/test-instance/README.md](../build/test-instance/README.md) for the fixture and encryption-mode matrix.
- Logs and diagnostics are printed through `build/test-instance/print-sanitized-log.sh` with structured field selection; passwords, password hashes, session
  cookies, tokens, and personal data are redacted, and redaction is verified with negative controls.
- Coverage is never claimed for unimplemented behavior; planned layers are marked as planned in the issue-to-test map and in the list above.

## Rejected alternatives

### nextcloud_testing framework (ChristophWurst/nextcloud_testing)

- **Rejected**: Adds an external dependency that abstracts the server bootstrap. The app-tutorial/calendar/groupfolders pattern of requiring the server's own
  `tests/bootstrap.php` directly is simpler, has no additional dependency, and is the documented Nextcloud approach.

### Docker Compose for CI integration tests

- **Rejected for CI**: The existing `build/test-instance/` Docker Compose setup remains the recommended local development environment, but checking out the
  server source directly in CI (as app-tutorial and calendar do) is faster, needs no Docker-in-Docker, and tests against the exact server code for each stable
  branch. The `full-cycle` job in `.github/workflows/nextcloud.yml` continues to provide the Docker-based end-to-end checks.

### Path filters for the phpunit job

- **Rejected**: Path filters (e.g. `dorny/paths-filter`) can hide required checks when a filtered-out job does not report a status. The issue explicitly
  requires failing explicitly when neither test suite runs; unconditional execution on every PR and push to `main` guarantees this.

### Single combined PHPUnit configuration

- **Rejected**: A single `phpunit.xml` mixing unit and integration tests would either require a server checkout for all tests (slow feedback loop) or fake the
  server boundary for integration tests (violates EG-TST-01). Separate configurations keep fast unit tests independent from the server-dependent integration
  tests.
