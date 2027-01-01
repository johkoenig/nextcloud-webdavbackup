<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# AGENTS.md — working rules for this repository

> Language: English. Code, commits, issues, pull requests, and these rules are English-only. Shared conventions live in
> [johkoenig/engineering-guidelines](https://github.com/johkoenig/engineering-guidelines): follow the documents and reference rule IDs where they add precision.
> The pinned guidelines version is recorded as `guidelines_version` in `.eg.yaml` (ADR-0003); consumers re-check rules whose `last-change` marker is
> semver-newer than the pin (ADR-0002).

## Non-negotiables

- CI is the gate: every push to `main` and every pull request must be green. Before every push, run the applicable repository-wide CI gates with their pinned
  tooling; after every push, verify that all required runs exist for the exact head SHA — missing or stale runs are missing evidence, never successful
  verification (EG-DEV-50, EG-COD-21). After merging, verify the `main` pipeline on the exact merge commit and record the merge commit and non-sensitive run
  links at the authoritative issue (EG-DEV-50).
- Pipeline ownership: each of the 39 pipeline-enforced Engineering Guidelines rules has exactly one complete, exclusive owning job, enforced by
  `.github/workflows/tools/check_pipeline_ownership.py`. The only shared cases are the reference-required DEV-50 full and metadata aggregates and DEV-31's
  separate blocking pull request and non-blocking issue metadata checks. PHPStan, coverage, multi-ecosystem dependency audits, Semgrep, and the PHP parser
  contracts run in their rule-owning jobs in `eg-pipeline.yml` (workflow `EG`). Pull request metadata has a dedicated blocking workflow, `eg-pr-metadata.yml`;
  issue metadata is handled independently by `eg-issue-metadata.yaml`. Coding-direct checks run in `ci.yml` (workflow `Product`), and product acceptance suites
  run in `nextcloud.yml` (workflow `Nextcloud`). Each merge-gate pipeline has exactly one aggregate required check; the ownership matrix and justified
  exceptions are in `docs/testing-strategy.md`. Guidelines-pin watch is a utility, not a rule check. CodeQL is supplemental non-blocking platform scanning;
  Semgrep remains the blocking EG-SEC-20 gate in `eg-pipeline.yml`.
- Never commit secrets, tokens, or personal data. Synthetic data only in tests, issues, docs, and examples (EG-SEC-10, EG-SEC-11).
- Commit messages follow Conventional Commits: mandatory scope, English imperative subject, at most 72 characters, no trailing period (EG-DEV-10). AI-assisted
  commits carry the EG-DEV-40 attribution: when the human developer is the Author (git metadata), crediting a known AI tool via `Co-Authored-By` is sufficient
  (an `Assisted-by: <model>` or `AI: <model>` line is recommended); when the AI tool is the Author, the human operator must be credited via
  `Co-Authored-By: <Name> <Email>`. CI checks the attribution.
- SemVer versions; release tags `vX.Y.Z` on `main`; snapshots and pre-releases (`-dev`, `-alpha`, `-rc`) are marked as pre-releases on GitHub and never
  published to the App Store (EG-DEV-11).

## AI-assisted contributions

This repository aligns its AI contribution rules with the [Nextcloud AI Contribution Policy](https://github.com/nextcloud/.github/blob/master/AI_POLICY.md),
which applies when contributing to Nextcloud community repositories (for example `nextcloud/app-certificate-requests`). The policy text stays in its
authoritative Nextcloud location; this section only references it and states the repository-specific rules.

- **Attribution (EG-DEV-40).** When the human developer is the Author (git metadata), crediting a known AI tool via `Co-Authored-By` is sufficient attribution;
  an `Assisted-by: <model>` or `AI: <model>` line naming the specific model is recommended. When the AI tool is the Author, the human operator is credited via
  `Co-Authored-By: <Name> <Email>`. Without AI assistance no authorship trailers are added. CI checks the attribution with
  `.github/workflows/tools/check_ai_attribution.py`.
- **Code comments.** Code comments document the code itself — behavior, signatures, and constraints the code cannot express. AI assistance is recorded in the
  commit message or metadata per EG-DEV-40, never in code comments.
- **DCO sign-offs.** `Signed-off-by` tags must come from a human, never from an AI agent. Only humans can legally certify the Developer Certificate of Origin.
- **Human accountability.** Fully AI-authored commits are permitted, but a human must always appear in the commit (as Author or Co-Author) and in the pull
  request, and carries responsibility for everything submitted. AI agents must not act on their own.
- **Licensing and copyright.** Contributors are responsible for ensuring AI-generated code contains no material from sources incompatible with this repository's
  license (AGPL-3.0-or-later). Ignorance of AI-generated provenance is not a defense.

## Single source of truth

- Keep each fact in one authoritative location and reference it from other documents instead of maintaining independent copies (EG-DOC-10).
- Required human- and machine-readable projections, such as the supported version window in `README.md` and `appinfo/info.xml`, must be updated atomically with
  their authoritative source and tests.
- Use `README.md` for the user-facing endpoint, authentication, and encryption contract; ADRs for architecture decisions (EG-DOC-40);
  `build/test-instance/README.md` for test execution; `docs/testing-strategy.md` for test structure and coverage mapping; and `CHANGELOG.md` for release history
  (EG-DOC-41).

## Implementation principles

- Pipeline helpers in `.github/workflows/tools/` use Python by default. PHP remains only for the parser-based contracts in `check_php_contracts.php` and
  `PhpContract/` and for Composer constraint semantics in `composer_fix_versions.php`; ADR-0011 records why these exceptions are technically necessary.
- Pipeline-script tests are optional because the scripts themselves are executable checks. When written, they live exclusively in `tests/pipeline/`; do not add
  a central tool-test job or tests elsewhere for these scripts. ADR-0011 and `docs/testing-strategy.md` record the owner-approved reference deviation.
- Prefer supported Nextcloud `OCP` interfaces and existing Sabre/DAV components over custom routines. Whenever a suitable Nextcloud API is available for every
  supported server version, use it instead of implementing the behavior yourself (EG-COD-13).
- Use `OCP\Security\IHasher` for password hashing instead of direct PHP hashing or a custom hasher.
- Prefer public `OCP` interfaces over private `OC` internals. Custom code or private API use requires a documented reason in the issue and, for architectural
  impact, an ADR.

## Supported Nextcloud versions

- Define both the minimum and maximum supported Nextcloud versions. `appinfo/info.xml` is the authoritative machine-readable source; state the same bounds in
  `README.md` and cover both boundary versions in the test matrices.
- The maximum may be advanced proactively to the next Nextcloud release when no breaking API changes are expected. Update the manifest, README, and test
  matrices together; support is confirmed by green tests on the new maximum.
- Verify API availability and compatible behavior across the full supported version window before using an API.

## DAV and security boundaries

- Validate hostile input at the application boundary, but preserve the raw request path when handing it to Sabre. Do not decode and reconstruct paths in a way
  that changes reserved delimiters or Unicode names.
- Authentication and authorization fail closed. Write methods and unsupported encryption follow the contract in `README.md` and the applicable ADRs; never
  silently fall back to ciphertext, private keys, or direct filesystem access.
- Changes to the externally visible DAV, authentication, or encryption contract require synchronized updates to the applicable issue or ADR, README, unit tests,
  real-HTTP tests, and changelog.

## Streaming and response emission

- Stream file content in bounded chunks and never buffer an entire file. Honor `Content-Length`, `HEAD`, `OPTIONS`, and requested byte ranges exactly.
- Test over-read, invalid ranges, and altered bytes with negative controls; verify large-file transfers by byte-level comparison (`cmp`), never through shell
  command substitution (EG-COD-52).

## Acceptance testing

- Unit tests alone are insufficient for routing, authentication, encryption, or data-path changes. Verify the exact revision on every supported Nextcloud major
  using the focused real-HTTP and rclone acceptance suites before merge and the `main` pipeline after merge (repo convention, `docs/testing-strategy.md`).
- Keep version matrices fail-fast disabled and require every leg. Use synthetic complete manifests, empty directories, Unicode and reserved-character names, and
  verify unchanged and single-file modification pulls.
- Classify every failure before changing product code, tests, or the verification method: product defect, test defect, harness or methodology defect, or
  pre-existing/environmental failure. Never weaken a test merely to make a run green; a claimed pre-existing failure requires a comparable base-branch run with
  the same pinned tooling. Report skipped or unexecuted checks as not run, with the affected check and reason (repo conventions, `docs/testing-strategy.md`;
  EG-COD-52).
- Admin-UI Playwright tests are not a substitute for DAV API tests. Do not claim coverage for unimplemented behavior; update `docs/testing-strategy.md` with the
  tests and their issue mapping.

## Diagnostics and platform contracts

- Reuse and extend `build/test-instance/print-sanitized-log.sh` instead of creating ad-hoc log printers. Use structured field selection, suppress sensitive
  logs, and test redaction with negative controls.
- Verify Nextcloud exception classes and fields against the pinned source for every supported version before catching or printing them; catch narrowly at the
  relevant trust boundary (EG-COD-40).
- Project-facing artifacts (issues, pull requests, commits, shared verification reports) use structured field selection and synthetic data: raw logs, request
  data, cookies, secrets, and unredacted stack traces are forbidden there; full stack traces belong only in access-controlled operational logs (EG-COD-40,
  EG-SEC-11).

## Review and issue metadata

- Every confirmed review finding produces a durable preventive artifact before the review closes: a rule plus an enforcement mechanism such as CI, a linter, a
  test, a template, or a named human-review gate; the artifact lives in its authoritative location (EG-DOC-10). After iterative fixes, re-review the final diff,
  including discarded or replaced approaches; evidence from an earlier revision is not evidence for the final head SHA (EG-DEV-50, EG-DEV-23).
- This repository has a single maintainer: self-approval is permitted (EG-DEV-20), and when the platform blocks self-approval the owner's functional acceptance
  may be documented as a visible pull request comment recording the checked issue acceptance criteria, each review gate judged not applicable with its reason,
  and the CI status for the exact head SHA.
- Every issue carries exactly one native type (`Bug`, `Feature`, `Task`) and at least one type label (`bug`, `enhancement`, `documentation`, `question`); area
  labels (`dependencies`, `ci`, `ui`, `security`, `testing`, `performance`) apply where applicable (EG-DEV-31). Project-specific extra labels in use:
  `guidelines`, `php`, `github_actions`, `run-verification`, `accessibility`, `good first issue`, `help wanted`, `small-fix`, and `release`. The
  `eg-issue-metadata.yaml` workflow labels incomplete issues with `needs-type` or `needs-label` and removes those markers once both layers are set. Pull request
  metadata and issue references are validated independently and blocking in `eg-pr-metadata.yml`. Existing issues are backfilled by a maintainer when touched,
  never guessed by automation.

## Architecture boundaries

- Read the applicable ADRs before changing endpoint URLs, authentication, account models, or encryption (EG-DOC-40).
- Do not expand transitional mechanisms when their replacement is already planned; implement the target architecture instead.
- Architecture changes require an issue and an ADR. Private storage APIs or direct filesystem access require explicit architecture review.

## Branch protection

`main` is protected by the repository ruleset: no direct pushes, no force pushes, and every change goes through a pull request with green required checks and an
approving review (EG-DEV-20). The private 0.x playground exception of the Engineering Guidelines expired when the repository went public; the authoritative
status policy lives in the Engineering Guidelines README ("Repository status"). Work branch names are enforced by `.github/workflows/tools/check_branch_name.py`
in CI (EG-DEV-21).
