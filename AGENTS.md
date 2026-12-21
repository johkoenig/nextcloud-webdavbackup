<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# AGENTS.md — working rules for this repository

> Language: English. Code, commits, issues, pull requests, and these rules are English-only. Shared conventions live in
> [johkoenig/engineering-guidelines](https://github.com/johkoenig/engineering-guidelines), currently work in progress: follow the documents, but do not
> reference rule numbers, they may change. Pinned guidelines version: v1.0.0 (see `.guidelines-version`).

## Non-negotiables

- CI is the gate: every push to `main` and every pull request must be green.
- Never commit secrets, tokens, or personal data. Synthetic data only in tests, issues, docs, and examples.
- Commit messages follow Conventional Commits: mandatory scope, English imperative subject, at most 72 characters, no trailing period.
- SemVer versions; release tags `vX.Y.Z` on `main`; snapshots and pre-releases (`-dev`, `-alpha`, `-rc`) are marked as pre-releases on GitHub and never
  published to the App Store.

## Single source of truth

- Keep each fact in one authoritative location and reference it from other documents instead of maintaining independent copies.
- Required human- and machine-readable projections, such as the supported version window in `README.md` and `appinfo/info.xml`, must be updated atomically with
  their authoritative source and tests.
- Use `README.md` for the user-facing endpoint, authentication, and encryption contract; ADRs for architecture decisions; `build/test-instance/README.md` for
  test execution; `docs/testing-strategy.md` for test structure and coverage mapping; and `CHANGELOG.md` for release history.

## Implementation principles

- Prefer supported Nextcloud `OCP` interfaces and existing Sabre/DAV components over custom routines. Whenever a suitable Nextcloud API is available for every
  supported server version, use it instead of implementing the behavior yourself.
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
- Test over-read, invalid ranges, and altered bytes with negative controls; verify large-file transfers with SHA-256.

## Acceptance testing

- Unit tests alone are insufficient for routing, authentication, encryption, or data-path changes. Verify the exact revision on every supported Nextcloud major
  using the focused real-HTTP and rclone acceptance suites before merge and the `main` pipeline after merge.
- Keep version matrices fail-fast disabled and require every leg. Use synthetic complete manifests, empty directories, Unicode and reserved-character names, and
  verify unchanged and single-file modification pulls.
- Admin-UI Playwright tests are not a substitute for DAV API tests. Do not claim coverage for unimplemented behavior; update `docs/testing-strategy.md` with the
  tests and their issue mapping.

## Diagnostics and platform contracts

- Reuse and extend `build/test-instance/print-sanitized-log.sh` instead of creating ad-hoc log printers. Use structured field selection, suppress sensitive
  logs, and test redaction with negative controls.
- Verify Nextcloud exception classes and fields against the pinned source for every supported version before catching or printing them.

## Architecture boundaries

- Read the applicable ADRs before changing endpoint URLs, authentication, account models, or encryption.
- Do not expand transitional mechanisms when their replacement is already planned; implement the target architecture instead.
- Architecture changes require an issue and an ADR. Private storage APIs or direct filesystem access require explicit architecture review.

## Project-specific branching rule

While this repository is private and the app is on a 0.x version, direct pushes to `main` are allowed. After the first stable release (or when the repo goes
public), every change goes through a pull request with passing CI and human review.
