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
- EG quality gates (Psalm, Semgrep, Composer audit, coverage floor) stay in the `php-quality` and `semgrep` jobs of the `EG` workflow; coding-direct lint,
  manifest, and tool checks stay in `Product`, separate from the slower instance suites in `Nextcloud`.
- The job fails explicitly when neither `test:unit` nor `test:integration` scripts are defined in `composer.json`.
- Sanitized Nextcloud logs are printed on failure (passwords, tokens, secrets, and keys are redacted).

### Coverage floor

- The existing 80% coverage floor (EG-COD-51) remains enforced in the `php-quality` job of the `EG` workflow via
  `.github/workflows/tools/check-coverage-floor.php` against the unit test coverage report. The Python pipeline tools in `.github/workflows/tools` carry their
  own 80% floor in the `python-contracts` job via `.github/workflows/tools/check_coverage_floor.py` (coverage.py, pinned in `requirements-ci.txt`). EG-COD-51
  measures coverage per language ("coverage tool follows the language"); the PHP and Python floors together cover all production code. Test code under `tests/`
  is excluded from both floors.

Local Python verification on Windows requires a UTF-8 environment: run with `PYTHONUTF8=1` (or Python 3.15+, which defaults to UTF-8 mode per PEP 686). The
default Windows cp1252 locale causes pre-existing encoding-dependent test failures (for example in `test_check_authors.py`) that are unrelated to pipeline-tool
changes; CI runs on Ubuntu with UTF-8 defaults and is unaffected.

### Guideline conformance (repo conventions; nearest V2 rules EG-COD-50 and EG-COD-52)

- **Real protocol tests (repo convention):** the `encryption-test`, `performance`, and `full-cycle` jobs in `.github/workflows/nextcloud.yml` execute the exact
  proposed app revision with the pinned Compose harness for every pull request and every push to `main`: the encryption test runs master-key mode on the highest
  supported major (35), the performance job is the only suite without encryption (also on 35), and the full cycle covers NC 34 and 35 with master keys. Per-user
  encryption coverage is tracked in a follow-up issue. Both revisions are recorded in the job summary. Unit tests and static CI are never claimed as
  substitutes, and issue acceptance criteria name the CI evidence when local execution is unavailable.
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
  per-file inventory). Real-HTTP tests validate v2 schema and source totals. `build/test-instance/generate-large-dataset.sh` creates a configurable synthetic
  dataset (default: 1000 files à 4 KiB) and `build/test-instance/performance-test.sh` measures PROPFIND/GET/HEAD response times against configurable thresholds
  (`RUN_PERF=1 ./regression-test.sh`). ADR-0009 records the format decision.
- [Issue #84](https://github.com/johkoenig/nextcloud-webdavbackup/issues/84): `tests/Unit/Routing/ServiceRouterTest.php` covers the `/dav/` prefix split, the
  reserved service root, and encoded lookalike segments; `tests/Unit/Dav/DavEndpointTest.php` and `tests/Unit/Dav/DavServerFactoryTest.php` run against the
  prefixed base URI. Real-HTTP tests probe the DAV tree below `/dav/` and verify that every unprefixed service-root path returns 404 without data (with and
  without credentials, including writes and encoded traversal), that traversal against `/dav/../` returns 404, and that write methods on DAV paths keep
  returning 403. ADR-0010 records the namespace decision.
- [Issue #95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95): Block A adds parser-based PHP gates for layers (COD-10), layout (COD-11), return
  and thrown-exception types (COD-31), exception handling (COD-40), and complete documentation (COD-60). `tests/Unit/Tools/PhpContractTest.php` covers positive
  and negative synthetic fixtures and CLI exit codes 0/1/2. Python file layout, return types, exception handling, and documentation use the adopted EG gates;
  DOC-32, LAW-20, SEC-10, and SEC-12 use their repository gates, with redaction tests for authorship failures. ADR-0011 records the layer contract, approved
  deviations, and fail-closed configuration behavior; unit and real-HTTP tests cover the strict configuration contract. Block B1 adds strict typing (COD-20,
  mypy --strict) and the Python coverage floor (COD-51, coverage.py). Block B2 adds the supply-chain gates: pinned installs and Docker image digest verification
  (COD-21, `check_pinned_installs.py` adapted from the EG template with Docker digest scanning covering plain, quoted-key, and YAML sequence forms with a full
  64-hex digest anchored at the end of the scalar), third-party license completeness across requirements-ci.txt and composer.json direct dependencies (LAW-21,
  `check_third_party_licenses.py` adapted with composer.json parsing and structured Package/License/Provenance table evidence), and dependency vulnerability
  audits with known-unfixed.json state handling for both pip (SEC-32, `check_dependency_audit.py` adapted from EG using the shared `known_unfixed` module) and
  Composer (SEC-32, repo-owned `check_composer_audit.py`). The known-unfixed state model requires ecosystem, id, package, version, issue, and reason per entry;
  matches by ecosystem + id + package + version; detects stale entries per ecosystem; verifies referenced issues are open and security-labeled through the
  GitHub API; and uses a fail-closed fix-availability tri-state (strict `<X` upper bounds identify fixes; inclusive bounds, wildcards, and unparseable
  constraints yield UNKNOWN, never proof of no fix). Each gate has focused positive and negative unit tests in `tests/`.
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

## Pipeline ownership

Every repository-defined check has exactly one owning pipeline and every pipeline has one aggregate required check:

| Workflow | Owned checks | Aggregate required check | |---|---|---| | `eg.yml` (`EG`) | Every check enforcing an EG 2.0 rule, including production-code scans
(Psalm, coverage, Composer audit, Semgrep) | `DEV-50: all checks are green before merge` | | `ci.yml` (`Product`) | Coding-direct checks without a direct EG
rule: PHP syntax/manifest validation and pipeline-tool tests | `product: coding checks are green before merge` | | `nextcloud.yml` (`Nextcloud`) | Product
acceptance suites on real Nextcloud instances | `product: Nextcloud suites are green before merge` |

Event-driven utilities are not merge gates and carry no rule-coded check names: `issue.yaml` performs non-blocking issue triage while blocking pull-request
metadata enforcement stays in `eg.yml`; `guidelines-watch.yml` compares the EG pin with upstream releases under ADR-0002/0003, not the application release gate.

### Pull request metadata label window

The `EG` workflow triggers on `pull_request` actions `opened`, `synchronize`, and `reopened` only; `labeled` and `unlabeled` triggers were removed because they
caused duplicate runs per SHA (cancelled zero-job runs and spurious "Expected" required checks in the UI). To preserve a window for maintainers to add type
labels after opening a PR, the `pr-metadata` job waits 30 seconds on the `opened` action only, then re-fetches the current pull request through the GitHub API
(`.github/workflows/tools/pr_event_refresh.py`) before running the metadata checks, so they evaluate current labels and body rather than the stale opened-event
snapshot. On `synchronize` and `reopened` there is no delay and no API call. The helper fails closed on API or configuration errors.

Temporary owner-approved deviation (2026-12-25): CodeQL default setup remains platform-level outside `eg.yml`. Semgrep is the blocking `SEC-20` gate in
`eg.yml`; revisit the deviation when Python Semgrep and blocking CodeQL alert evaluation are implemented.

## Test pyramid and gate ownership

Every gate and acceptance layer has an owning issue and a current verification command. Workflow names refer to `.github/workflows/`; local commands run from
the repository root unless noted.

- **PHP quality gates** (EG / `DEV-50: PHP quality gates pass`, `SEC-20: Semgrep PHP SAST gate is green`): composer validate, lockfile install, the COD-10,
  COD-11, COD-31, COD-40, and COD-60 parser-based contracts, Psalm, unit tests with the 80% coverage floor, Composer dependency audit with known-unfixed state
  (SEC-32), Semgrep SAST. Owning issues: [#3](https://github.com/johkoenig/nextcloud-webdavbackup/issues/3),
  [#4](https://github.com/johkoenig/nextcloud-webdavbackup/issues/4), [#6](https://github.com/johkoenig/nextcloud-webdavbackup/issues/6),
  [#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95). Verification: `composer run lint`, `composer run psalm`, `composer run test:unit`,
  `composer run test:coverage:floor`, `python3 .github/workflows/tools/check_composer_audit.py`, and
  `php .github/workflows/tools/check_php_contracts.php <rule>`.

- **Python contract gates** (EG / `DEV-50: Python contracts pass (COD-11, COD-20, COD-31, COD-40, COD-51, COD-60)`): file layout, strict typing (mypy --strict),
  distinct return types, exception handling, 80% coverage floor (coverage.py), complete documentation, and pip dependency audit with known-unfixed state
  (SEC-32) for the pipeline assistants and their root tests. Owning issue: [#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95). Verification
  (all commands run from the repository root): `python3 -m unittest discover -s tests -p 'test_python_layout.py'`,
  `python3 .github/workflows/tools/check_strict_typing.py`, `python3 .github/workflows/tools/check_return_types.py`,
  `python3 .github/workflows/tools/check_exception_handling.py`, `python3 .github/workflows/tools/check_coverage_floor.py`,
  `python3 .github/workflows/tools/check_docstrings.py`, and `python3 .github/workflows/tools/check_dependency_audit.py`.

- **Supply-chain gates** (EG / `DEV-50: repository contracts are met`, `DEV-50: Python contracts pass`, `DEV-50: PHP quality gates pass`): pinned install and
  Docker image digest verification (COD-21), third-party license completeness across Python and PHP direct manifest dependencies (LAW-21), and dependency
  vulnerability audits with known-unfixed state for both pip and Composer (SEC-32). Owning issue:
  [#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95). Verification (all commands run from the repository root):
  `python3 .github/workflows/tools/check_pinned_installs.py`, `python3 .github/workflows/tools/check_third_party_licenses.py`,
  `python3 .github/workflows/tools/check_dependency_audit.py` (requires pip-audit from requirements-ci.txt), and
  `python3 .github/workflows/tools/check_composer_audit.py` (requires Composer on PATH or a composer.phar).

  **Direct-dependency scope (owner-selected interpretation boundary):** EG-LAW-21 covers DIRECT manifest pins only — `requirements-ci.txt` entries and
  `composer.json` `require`/`require-dev` — and DIRECT license entries in THIRD-PARTY-LICENSES.md tables. Transitive dependencies are intentionally out of
  scope: no transitive Python lockfile is added and the license inventory is not expanded to transitive packages.

  **Known-unfixed state model (EG-SEC-32):** `known-unfixed.json` at the repository root is shared by the pip and Composer audit gates. Every entry requires
  nonempty string fields `ecosystem` (`pip` or `composer`), `id`, `package`, `version` (locked/audited), `issue` (`#N` or GitHub issue URL), and `reason`;
  malformed entries fail closed. Entries match findings by ecosystem + id + package + version, so one ecosystem or version cannot authorize another. Stale
  entries (no longer matching a current finding of their ecosystem) fail with removal instructions. State is loaded and validated BEFORE any no-manifest or
  no-lock early return, so malformed state exits 2 and stale entries fail even when the manifest or lockfile disappears; empty state may still skip without
  network access. When entries exist, each referenced issue is verified through the GitHub API to be open, carry the `security` label, and not be a pull request
  (requires `issues: read` permission and `GITHUB_TOKEN`). Full issue URLs must reference the current repository (GITHUB_REPOSITORY, case-insensitive);
  foreign-repository URLs are rejected. `#N` always means the current repository. Issue state failures (closed, missing label, pull request object) exit 1;
  infrastructure, configuration, foreign-URL, and API failures exit 2. Issue titles, bodies, and contributor identities are never printed. Fix availability is a
  fail-closed tri-state: every comparator token must full-match a recognized pattern; strict `<X` upper bounds identify X as a fix; any unrecognized token
  anywhere (inclusive bounds `<=X`, wildcards, exact versions, space-separated multi-comparator segments, trailing garbage) yields UNKNOWN, which takes priority
  over AVAILABLE and fails closed for allowlisted entries. Scanner exit codes other than 0/1 fail closed even with valid JSON; scanner exit 1 with zero parsed
  findings is inconsistent and exits 2. Strict JSON shape is enforced for both ecosystems: malformed scanner output raises ValueError and exits 2 instead of
  silently flattening to zero findings.

- **Unit and integration suites on NC 34 and NC 35** (Nextcloud / `phpunit NC stable34`, `phpunit NC stable35`). Owning issue:
  [#24](https://github.com/johkoenig/nextcloud-webdavbackup/issues/24). Verification: `composer run test:unit`, `composer run test:integration` (integration
  requires a server checkout with the app under `apps/webdavbackup`).

- **Repository contract and generic quality gates** (EG / `DEV-50: quality gates pass`, `DEV-50: repository contracts are met`,
  `DEV-31: PR type and label are set`): required files, SPDX headers, markdownlint, mdformat, commit messages, PR metadata, documentation links (DOC-32),
  contributor completeness (LAW-20), secret scanning (SEC-10), authorship placement (SEC-12), pinned installs and Docker image digests (COD-21), and third-party
  license completeness (LAW-21). Owning issues: [#5](https://github.com/johkoenig/nextcloud-webdavbackup/issues/5),
  [#7](https://github.com/johkoenig/nextcloud-webdavbackup/issues/7), [#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95). Verification:
  `python3 .github/workflows/tools/check_spdx_headers.py`, `.github/workflows/tools/lint-commit-messages.sh <rev-range>`, `markdownlint-cli2`,
  `mdformat --check`, `check_doc_links.py`, `check_authors.py`, `check_secrets.py`, `check_authorship.py`, `check_pinned_installs.py`, and
  `check_third_party_licenses.py`.

- **Coding-direct checks** (Product / `product: PHP syntax and manifest are valid`, `product: pipeline tool tests pass`): PHP lint, info.xml validation, and
  pipeline-tool contract tests. Owning issues: [#5](https://github.com/johkoenig/nextcloud-webdavbackup/issues/5),
  [#7](https://github.com/johkoenig/nextcloud-webdavbackup/issues/7). Verification: `composer run lint`, `python3 -m unittest discover -s tests -p 'test_*.py'`.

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
  server boundary for integration tests (violates EG-COD-50). Separate configurations keep fast unit tests independent from the server-dependent integration
  tests.
