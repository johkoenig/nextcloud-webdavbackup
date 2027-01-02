<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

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
  `nextcloud/ocp` package. Faking stays at the I/O boundary (EG-COD-50); the class under test is never faked.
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
- Actions are pinned to full commit SHAs (EG-SEC-21).
- `fail-fast: false` for the version matrix so one leg's failure does not cancel the others.
- EG quality gates stay in the reference-aligned `EG` workflow in `eg-pipeline.yml`, with one owning job per pipeline-enforced rule. PHPStan, Semgrep, the
  multi-ecosystem dependency audit (pip, Composer, npm), and the productive coverage floor run in `strict-typing`, `semgrep`, `dependency-audit`, and
  `coverage`; the PHP parser contracts are distributed to their rule-owning jobs. Optional pipeline-script tests live exclusively in `tests/pipeline/`;
  coding-direct lint and manifest checks stay in `Product`, separate from the slower instance suites in `Nextcloud`.
- The job fails explicitly when neither `test:unit` nor `test:integration` scripts are defined in `composer.json`.
- Sanitized Nextcloud logs are printed on failure (passwords, tokens, secrets, and keys are redacted).

### Coverage floor

- The 80% coverage floor (EG-COD-51) is enforced in the `coverage` job of the `EG` workflow via the Python helper
  `.github/workflows/tools/check_coverage_floor.py` against the unit-test Clover report. `tests/phpunit.unit.xml` defines productive PHP source as `lib/` and
  explicitly excludes tests, CI definitions, build output, and vendor code. The Python pipeline assistants in `.github/workflows/tools` are accompanying
  repository automation, not distributable product source, so they have layout and static contracts but no productive-code coverage floor. Their optional tests
  live exclusively in `tests/pipeline/`. ADR-0011 records this scope explicitly.

Local Python verification on Windows requires a UTF-8 environment: run with `PYTHONUTF8=1` (or Python 3.15+, which defaults to UTF-8 mode per PEP 686). The
default Windows cp1252 locale causes pre-existing encoding-dependent test failures (for example in `test_check_authors.py`) that are unrelated to pipeline-tool
changes; CI runs on Ubuntu with UTF-8 defaults and is unaffected.

### Guideline conformance (EG-COD-50 and EG-COD-52)

- **Real protocol tests (repo convention):** the `encryption-test` and `full-cycle` jobs in `.github/workflows/nextcloud.yml` execute the exact proposed app
  revision with the pinned Compose harness for every pull request and every push to `main`: the encryption test runs master-key mode on the highest supported
  major (35), and the full cycle covers NC 34 and 35 with master keys. Per-user encryption coverage is tracked in a follow-up issue. Both revisions are recorded
  in the job summary. Unit tests and static CI are never claimed as substitutes, and issue acceptance criteria name the CI evidence when local execution is
  unavailable.
- **Assertion rigor (EG-COD-52):** statuses are asserted exactly via `assert_status`, and `assert_no_server_error` rejects every unexpected 5xx response. The
  single intentional exception is the invalid-`exposed_home_users` negative control, which requires HTTP 500, a sanitized DAV error, no backup entries, and no
  parser details (ADR-0011). Complete resource sets are compared (exact PROPFIND child sets and full source/destination inventories). Data transfers are
  verified by byte-level comparison (`cmp` in `assert_byte_identity`); shell command substitution is never used to establish byte identity.
  `run_negative_controls` proves that wrong statuses, extra resources, and altered bytes fail.
- **Failure classification (repo convention):** before changing product code, tests, or the verification method, every failure is classified as a product defect
  (fix the product code with a regression test), a test defect (fix the test or fixture), a harness or methodology defect (fix the pinned harness or
  verification method), or a pre-existing/environmental failure (a comparable base-branch run with the same pinned tooling reproduces it). A test is never
  weakened merely to make a run green.
- **Not-run evidence (repo convention):** skipped, unavailable, or unexecuted checks are reported as not run, naming the affected check and the reason.
  Unrelated successful checks never replace missing evidence.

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
  per-file inventory). Real-HTTP tests validate v2 schema and source totals. ADR-0009 records the format decision.

- [Issue #84](https://github.com/johkoenig/nextcloud-webdavbackup/issues/84): `tests/Unit/Routing/ServiceRouterTest.php` covers the `/dav/` prefix split, the
  reserved service root, and encoded lookalike segments; `tests/Unit/Dav/DavEndpointTest.php` and `tests/Unit/Dav/DavServerFactoryTest.php` run against the
  prefixed base URI. Real-HTTP tests probe the DAV tree below `/dav/` and verify that every unprefixed service-root path returns 404 without data (with and
  without credentials, including writes and encoded traversal), that traversal against `/dav/../` returns 404, and that write methods on DAV paths keep
  returning 403. ADR-0010 records the namespace decision.

- [Issue #95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95): parser-based PHP gates enforce layers (COD-10), layout (COD-11), return and
  thrown-exception types (COD-31), exception handling (COD-40), and complete documentation (COD-60) in their respective owning jobs.
  `tests/Unit/Tools/PhpContractTest.php` covers positive and negative synthetic fixtures and CLI exit codes 0/1/2. Python file layout, return types, exception
  handling, and documentation use the adopted EG gates; DOC-32, LAW-20, SEC-10, and SEC-12 use their repository gates, with redaction tests for authorship
  failures. ADR-0011 records the layer, layout, package, and accompanying-code contracts plus fail-closed configuration behavior; unit and real-HTTP tests cover
  the strict configuration contract.

- [Issue #24](https://github.com/johkoenig/nextcloud-webdavbackup/issues/24): the PHPUnit unit and integration suites and the NC 34/35 `phpunit` matrix remain
  authoritative for the existing PHP test pyramid.

- [Issue #91](https://github.com/johkoenig/nextcloud-webdavbackup/issues/91): `tests/Unit/Account/` covers the account list model (`BackupAccountListTest`,
  `BackupAccountTest`), password policy (`PasswordPolicyTest`: minimum length 16, instance policy event honoured), and password generation
  (`PasswordGeneratorTest`: 32 characters, no `:` in the alphabet). `tests/Unit/Auth/BackupAccountAuthTest.php` covers credential verification against the
  account list (wrong handle, wrong password, empty list, invalid JSON all fail closed). `tests/Unit/Controller/SettingsControllerTest.php` covers the admin API
  endpoints (status, set password with policy rejection, generate password). `tests/Unit/Settings/` covers the admin section and settings form.
  `tests/Integration/Account/BackupAccountListIntegrationTest.php` and `tests/Integration/Auth/BackupAccountAuthIntegrationTest.php` exercise the real
  `IAppConfig` and `IHasher` services including password rotation invalidating the old secret. `tests/E2E/admin-settings.spec.js` covers the Vue admin UI
  browser journeys on real NC 34 and NC 35 instances through issue #109: rendering, status, generation, password set/rotation, minimum length and one-time
  secret display. The `ui-e2e` job in `.github/workflows/nextcloud.yml` runs it on the exact PR head; ESLint, Stylelint and the Vite build run in the Product
  `frontend` job.

- [Issue #108](https://github.com/johkoenig/nextcloud-webdavbackup/issues/108): `build/test-instance/settings-api-test.py` exercises the real settings routes
  over HTTP on NC 34 and NC 35, including admin authentication, version-correct CSRF failures, JSON schemas, hash-only persistence, credential rotation, and
  synthetic instance-policy rejection. The `settings-api` matrix uses the shared exact-revision provisioning and sanitized diagnostics; the existing PHPUnit and
  DAV/rclone suites remain authoritative for their protocol coverage.

- [Issue #106](https://github.com/johkoenig/nextcloud-webdavbackup/issues/106): `build/test-instance/install-app.sh` is the shared exact-revision installer for
  DAV, full-cycle, settings-API, and UI provisioning. It copies all required app directories and runner-built assets and verifies SHA-256 provenance;
  `app-readiness.sh` checks the app settings route, generated asset, and DAV response with bounded polling. The `ui-e2e` and `settings-api` matrices run on NC
  34 and NC 35 with `fail-fast: false`, exact app and pinned harness revisions, and always-on teardown and sanitized evidence.

- [Issue #105](https://github.com/johkoenig/nextcloud-webdavbackup/issues/105): the aggregate gate and shared needs evaluator make every Nextcloud suite
  blocking. `tests/pipeline/test_check_aggregate_gate.py` covers success, failure, cancellation, unexpected skip, and legitimate pull-request-only skips;
  sanitized evidence requirements are enforced in `.github/workflows/nextcloud.yml`.

- [Issue #96](https://github.com/johkoenig/nextcloud-webdavbackup/issues/96): unit tests in `tests/Unit/Dav/` cover the shared `CaseCollisionGuard` (folder and
  file collisions, Unicode case folding, identical names, trailing-slash rendering) and its use in `HomeDirectoryNode` (nested full-path messages, path
  threading through the collection chain) and `FilesAppCollection` (user home colliding with the app manifest), plus the `DavInvoker` message pass-through while
  generic 403 messages stay sanitized. `tests/Integration/Dav/CaseInsensitiveCollisionIntegrationTest.php` exercises the real app DAV tree over real OCP folder
  nodes: PROPFIND on a directory with `Documents` and `documents` returns 403 naming both colliding paths. `build/test-instance/regression-test.sh` adds the
  real-HTTP negative control: it creates a case-variant sibling through the synthetic user's own WebDAV, asserts the 403 with both DAV paths at and below the
  colliding collection, removes the fixture, and verifies recovery. ADR-0012 records the fail-closed decision.

- [Issue #97](https://github.com/johkoenig/nextcloud-webdavbackup/issues/97): `tests/Unit/Controller/SettingsControllerTest.php` covers the status endpoint's
  `windowsCompatibility` field for both the enabled and disabled states via a stubbed files `SettingsService`.
  `tests/Integration/Controller/SettingsControllerIntegrationTest.php` verifies the field is present and boolean against the real Nextcloud services.
  `tests/E2E/admin-settings.spec.js` covers the warning banner on a real NC 35 instance whose fresh install has Windows-compatible filenames disabled by
  default: the banner is visible and shows the occ enable command. The `ui-e2e` job in `.github/workflows/nextcloud.yml` runs it on the exact PR head.

- [Issue #109](https://github.com/johkoenig/nextcloud-webdavbackup/issues/109): the Playwright suite uses shared NC 34/35 login, synthetic reset, and
  response-wait helpers. `playwright.config.js` sets `workers: 1` and disabled retries; the CI job sets `cache_app_config=false` and passes `--repeat-each=2`,
  making order and repetition deterministic. Before every test, `resetSyntheticAccount()` deletes the synthetic `accounts` and `exposed_home_users` keys through
  `occ` in the disposable server checkout; local runs must set `E2E_SERVER_ROOT`. Only the integrated settings-to-DAV authentication smoke remains in
  `tests/E2E/`; duplicate general-purpose DAV specs stay in the authoritative curl/rclone suites. Failure output and artifacts are sanitized or suppressed
  before publication.

- [Issue #107](https://github.com/johkoenig/nextcloud-webdavbackup/issues/107): `tests/Unit/App.spec.js` and `tests/Unit/settingsApi.spec.js` run in Vitest with
  jsdom and Vue Test Utils. They cover password validation, URL generation with and without `OC.generateUrl`, successful and failed API responses,
  busy/duplicate-action prevention, and status, success, error, and one-time-secret transitions. `npm test` and `npm run test:coverage` run in the Product
  `frontend` job without a frontend coverage threshold.

- [Issues #98](https://github.com/johkoenig/nextcloud-webdavbackup/issues/98) and [#99](https://github.com/johkoenig/nextcloud-webdavbackup/issues/99) are
  closed as `Duplicate` and do not add independent coverage. The implemented Vue/Vite admin frontend is covered by #91 and #107; the Playwright suite is owned
  by #109. The original general-purpose WebDAV scope stays in the authoritative curl/rclone suites rather than duplicate Playwright specs.

- [Issue #35](https://github.com/johkoenig/nextcloud-webdavbackup/issues/35) remains open and planned: private acceptance on reproducible private infrastructure
  is not replaced by the public NC 34/35 suites.

- [Issue #110](https://github.com/johkoenig/nextcloud-webdavbackup/issues/110): this document is the authoritative alignment of the final test pyramid,
  commands, matrices, reset and artifact rules, and issue-to-test map; exact-head CI evidence is linked from its pull request.

- [Issue #104](https://github.com/johkoenig/nextcloud-webdavbackup/issues/104): umbrella issue coordinating the Vue admin UI and backend CI verification
  reliability. Its acceptance criteria TEST-01 through TEST-14 are verified by the implementation siblings #105 through #110: blocking aggregate gates and
  sanitized evidence (#105), exact-revision shared provisioning (#106), Vitest frontend coverage and quality gates (#107), real-HTTP settings API coverage
  (#108), Playwright stabilization and isolation (#109), and documentation alignment (#110). Final CI evidence for the exact head SHA is recorded in the linked
  pull request; post-merge `main` verification is recorded before the umbrella is closed.

Every matrix uses `fail-fast: false`; the exact app revision and sanitized measurements are recorded in the job summary, and Compose-based jobs also record the
pinned harness revision. Later M1 account, permission, and IP-pinning behavior is not implemented, so no coverage is claimed for it. Each later M1 security
feature requires its adversarial automated test before its own merge.

## Pipeline ownership

Every one of the 39 pipeline-enforced EG 3.0 rules has exactly one complete, exclusive owning job. Every merge-gate pipeline has one aggregate required check:

| Workflow | Owned checks | Aggregate required check |
|---|---|---|
| `eg-pipeline.yml` (`EG`) | The EG 3.0 quality gates assigned by `check_pipeline_ownership.py` | `DEV-50: all checks are green before merge` |
| `eg-pr-metadata.yml` (`EG PR Metadata`) | Blocking pull request labels and issue references | `DEV-50: metadata checks are green before merge` |
| `ci.yml` (`Product`) | Coding-direct checks without a direct EG rule: PHP syntax, manifest validation, frontend build, ESLint, Stylelint, Vitest and coverage | `product: coding checks are green before merge` |
| `nextcloud.yml` (`Nextcloud`) | Product acceptance suites on real Nextcloud instances, including the admin-UI Playwright suite | `product: Nextcloud suites are green before merge` |

Only two rules have more than one owner, both for a documented reason. DEV-50 requires independent full and pull request metadata aggregates; DEV-31 separates
blocking pull request metadata from non-blocking issue triage. `check_pipeline_ownership.py` rejects every other missing, duplicate, unexpected, or misnamed
owner. The same gate validates that every multi-job workflow has exactly one `if: always()` aggregate whose `needs` list covers all other jobs. Synthetic
regression tests live in `tests/pipeline/test_check_pipeline_ownership.py`; no separate static workflow checker is maintained. The EG workflow retains the
reference job and step names except for documented consumer adaptations and product-specific consolidated jobs such as `semgrep`. DOC-30 owns Markdown lint,
canonical formatting, and the CommonMark example-fence check; DOC-31 separately owns read-only table-compaction verification.

Pipeline-script tests are optional because the scripts themselves are executable checks; writing tests for them would otherwise be tests for tests. The owner
explicitly approved this optionality and removal of the reference's central `tool-tests` job. This is a documented reference-implementation deviation, not a
local rule catalog or a change to `.eg.yaml`. When such tests are written, they live exclusively in `tests/pipeline/`; no central tool-test job is required.

`eg-issue-metadata.yaml` performs non-blocking issue triage with independent native-type and label handling. `guidelines-watch.yml` compares the EG pin with
upstream releases under ADR-0002/0003; neither utility is an application release gate. `eg-release-tag.yml` runs only through explicit owner dispatch, waits for
exact-head CI, and then creates the requested release.

### Pull request metadata label window

The dedicated `EG PR Metadata` workflow triggers on `pull_request` actions `opened`, `synchronize`, `reopened`, `labeled`, and `unlabeled`, so label-only
changes do not rerun the full quality and product pipelines. On `opened` and `unlabeled`, the metadata helpers wait 30 seconds and re-fetch current pull request
state through the GitHub API before validation. Other actions validate their event snapshots without sleeping. API and configuration failures fail closed.

Semgrep is the blocking EG-SEC-20 gate in `eg-pipeline.yml`. No separate CodeQL workflow or CodeQL evidence is claimed in this repository.

## Test pyramid and gate ownership

Every gate and acceptance layer has an owning issue and a current verification command. Workflow names refer to `.github/workflows/`; local commands run from
the repository root unless noted. The `encryption-test`, `full-cycle`, `settings-api`, and `ui-e2e` jobs explicitly use the exact pull-request head or push SHA
for the app; the `phpunit` job uses the event checkout ref (the pull-request merge ref on `pull_request` events). Compose-based acceptance jobs also use the
pinned harness. Mutable branch provisioning is not used, and job summaries record the app, Nextcloud, and tool revisions; Compose-based jobs also record the
pinned harness revision.

- **PHP quality gates** (EG / `COD-10: code is organized in clear layers`, `COD-20: strict typing is enforced`, `COD-51: productive code coverage meets floor`,
  `SEC-20: Semgrep PHP SAST gate is green`, `SEC-32: known vulnerabilities are handled by state`): Composer validation, locked install, the COD-10, COD-11,
  COD-31, COD-40, and COD-60 parser-based contracts, PHPStan at maximum level with strict rules, unit tests with the 80% productive-code coverage floor, pip,
  Composer and npm dependency audit, and Semgrep SAST. Owning issues: [#3](https://github.com/johkoenig/nextcloud-webdavbackup/issues/3),
  [#4](https://github.com/johkoenig/nextcloud-webdavbackup/issues/4), [#6](https://github.com/johkoenig/nextcloud-webdavbackup/issues/6),
  [#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95). Verification: `composer run lint`, `composer run phpstan`, `composer run test:unit`,
  `composer run test:coverage`, `composer run test:coverage:floor`, `python3 .github/workflows/tools/check_dependency_audit.py`, and
  `php .github/workflows/tools/check_php_contracts.php <rule>`. The npm leg uses `npm audit --package-lock-only --json` against the locked dependency tree.
  Targeted overrides keep the Nextcloud toolchain on fixed transitive releases. The sole current known-unfixed finding is `elliptic` / `GHSA-848j-6mx2-7j84`,
  tracked by [#133](https://github.com/johkoenig/nextcloud-webdavbackup/issues/133); fix availability is re-evaluated on every run.
- **Frontend gates** (Product / `frontend`): `npm ci`, `npm run lint`, `npm run stylelint`, `npm test`, `npm run test:coverage`, and `npm run build` verify the
  Vue sources, unit behavior, and generated assets. The `ui-e2e` matrix in Nextcloud runs `npm run test:e2e -- --repeat-each=2 --reporter=github,html` against
  NC 34 and NC 35 with synthetic credentials. Its always-on artifact is produced only after `tests/E2E/support/sanitize_artifacts.py` and contains at most the
  HTML report and sanitized diagnostics; failure reports, screenshots, traces, videos, archives, raw logs, request data, and cookies are suppressed or never
  uploaded. The job summary records the exact app SHA, server ref, NC version, Node version, and Playwright version.
- **Settings HTTP API on NC 34 and NC 35** (Nextcloud / `settings-api NC 34`, `settings-api NC 35`). Owning issue:
  [#108](https://github.com/johkoenig/nextcloud-webdavbackup/issues/108). Verification: `python3 build/test-instance/settings-api-test.py` with `NC_URL`,
  `SERVER_ROOT`, and synthetic admin and non-admin credentials. The job uses the shared exact-revision installer and readiness probe; the existing PHPUnit and
  DAV/rclone suites remain authoritative for their protocol coverage.
- **Python contract and tool gates** (EG / `COD-20: strict typing is enforced`, `COD-31: return values use distinct types`,
  `COD-40: exceptions are never swallowed`, `COD-52: tests assert defined expectations`, `COD-60: code is fully documented at every level`): strict typing (mypy
  --strict), distinct return types, exception handling, assertion rigor, complete documentation, repository layout, and accompanying-code scope each run in
  their exclusive rule-owning job, not in a central tool-test job or duplicated in `Product`. Optional pipeline-script tests live exclusively in
  `tests/pipeline/`. Owning issue: [#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95). Verification (all commands run from the repository
  root): `python3 -m unittest discover -s tests/pipeline -p 'test_*.py'`, `python3 .github/workflows/tools/check_strict_typing.py`,
  `python3 .github/workflows/tools/check_return_types.py`, `python3 .github/workflows/tools/check_exception_handling.py`,
  `python3 .github/workflows/tools/check_test_assertions.py`, and `python3 .github/workflows/tools/check_docstrings.py`.
- **Unit and integration suites on NC 34 and NC 35** (Nextcloud / `phpunit NC stable34 PHP 8.3.16`, `phpunit NC stable35 PHP 8.3.16`). Owning issue:
  [#24](https://github.com/johkoenig/nextcloud-webdavbackup/issues/24). Verification: `composer run test:unit`, `composer run test:integration` (integration
  requires a server checkout with the app under `apps/webdavbackup`).
- **Repository contract and generic quality gates** (EG / `DOC-30: markdown files are lint-clean and formatted`, `DOC-31: tables are compact`,
  `LAW-11: SPDX headers are present`): required files, SPDX headers, markdownlint, mdformat, CommonMark example fences, read-only table compaction, commit
  messages, documentation language and links (DOC-11/DOC-32), contributor completeness (LAW-20), secret and PII scanning (SEC-10/SEC-11), and authorship
  placement (SEC-12). Pull request labels and `Refs #NN` issue references are separate blocking gates in `EG PR Metadata` (DEV-30/DEV-31). Owning issues:
  [#5](https://github.com/johkoenig/nextcloud-webdavbackup/issues/5), [#7](https://github.com/johkoenig/nextcloud-webdavbackup/issues/7),
  [#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95). Verification: `python3 .github/workflows/tools/check_spdx_headers.py`,
  `npx --yes @commitlint/cli@19.8.1 --from <base> --to <head>`, `markdownlint-cli2`, `mdformat --check`,
  `python3 .github/workflows/tools/compact_tables.py --check <files>`, `check_doc_links.py`, `check_authors.py`, `check_secrets.py`, `check_pii.py`, and
  `check_authorship.py`.
- **Coding-direct checks** (Product / `product: PHP syntax and manifest are valid`): PHP lint and info.xml validation only. Owning issues:
  [#5](https://github.com/johkoenig/nextcloud-webdavbackup/issues/5) and [#7](https://github.com/johkoenig/nextcloud-webdavbackup/issues/7). Verification:
  `composer run lint`.
- **Focused real-HTTP verification** of the exact app revision with master-key encryption on NC 35 (Nextcloud / `verify NC 35 encryption=master`). Owning
  issues: [#23](https://github.com/johkoenig/nextcloud-webdavbackup/issues/23) and [#153](https://github.com/johkoenig/nextcloud-webdavbackup/issues/153).
  Verification: `cd build/test-instance && ./regression-test.sh` (encryption modes per [build/test-instance/README.md](../build/test-instance/README.md)),
  including the per-user per-file metadata refusal negative control.
- **Full-cycle pull verification** on NC 34/35 with pinned rclone (Nextcloud / `full cycle NC 34`, `full cycle NC 35`). Owning issues:
  [#15](https://github.com/johkoenig/nextcloud-webdavbackup/issues/15), [#25](https://github.com/johkoenig/nextcloud-webdavbackup/issues/25). Verification:
  `RUN_RCLONE=1 ./regression-test.sh ... master` and `NC_LARGE_FILE_BYTES=33554432 ./regression-test.sh ... master` from `build/test-instance/`.
- **Performance evidence** is limited to the full-cycle 32 MiB streamed GET, HEAD, and Range checks. No dedicated performance or soak suite is implemented or
  claimed; representative scale and soak verification remains a roadmap item.
- **Private acceptance** on reproducible private infrastructure (planned, no public workflow yet). Owning issues:
  [#29](https://github.com/johkoenig/nextcloud-webdavbackup/issues/29) and [#35](https://github.com/johkoenig/nextcloud-webdavbackup/issues/35). Verification:
  planned; the environment must be reproducible from synthetic inputs and pin the tested app revision. The local Docker deployment tooling completed in #32
  (single container, SQLite, synthetic data) is documented in [build/test-instance/README.md](../build/test-instance/README.md#local-docker-deployment); the
  private acceptance run itself is still planned.
- **Pre-public audit** before any visibility change (planned, no CI gate). Owning issue: [#14](https://github.com/johkoenig/nextcloud-webdavbackup/issues/14).
  Verification: planned; audit evidence must be reproducible before the repository becomes public.

### Documentation accuracy gate

- Before merge, a named human reviewer checks every documented command and job name against the exact head SHA. Automated Markdown, link, SPDX, secret, and PII
  gates do not replace this review.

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
  server boundary for integration tests (violates EG-COD-50). Separate configurations keep fast unit tests independent from the server-dependent integration
  tests.

### Cypress

- **Rejected**: Playwright is the existing pinned browser runner with Nextcloud community patterns and the implemented admin-settings suite. Introducing a
  second browser framework would add tooling and coverage overlap without a demonstrated benefit.

### Duplicate Playwright DAV coverage

- **Rejected**: The curl and rclone suites remain authoritative for protocol, byte, encryption, and negative-control verification. Playwright retains only the
  integrated settings-to-DAV authentication smoke; duplicating general-purpose DAV specs would create two sources of protocol truth.

### Unchanged `local-docker` CI

- **Deferred**: The self-contained `local-docker` deployments remain a developer option and are not an additional CI gate. CI continues to use the pinned
  harness and exact app revision; changing the local-docker CI model requires a separate, reproducibility-focused change.

### Immediate `@nextcloud/e2e-test-server` adoption

- **Deferred**: The current server-checkout and pinned Compose harness remain the verified acceptance path. Adoption of `@nextcloud/e2e-test-server` requires a
  separate compatibility and reproducibility review; it is not assumed by this strategy.

### Component and visual tests

- **Deferred**: Vitest covers frontend unit behavior and Playwright covers admin UI journeys. No component-test or visual-regression coverage is claimed; adding
  either requires a separate test design, fixture model, and artifact policy.

### Sharding

- **Deferred**: The admin-settings suite intentionally uses one worker, isolated synthetic reset, and no retries. Sharding is considered only after state
  isolation and exact-head evidence show that parallel execution remains deterministic; speed must not weaken the reset model.
