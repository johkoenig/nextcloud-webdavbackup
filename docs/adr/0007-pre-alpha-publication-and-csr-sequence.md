<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# ADR-0007: Pre-alpha publication and certificate CSR only after audit and owner confirmation

- Status: accepted
- Date: 2026-12-21
- Issue: [#21](https://github.com/johkoenig/nextcloud-webdavbackup/issues/21) (umbrella), [#14](https://github.com/johkoenig/nextcloud-webdavbackup/issues/14)
  (pre-public audit), [#30](https://github.com/johkoenig/nextcloud-webdavbackup/issues/30) (publication and rulesets),
  [#8](https://github.com/johkoenig/nextcloud-webdavbackup/issues/8) (CodeQL), [#31](https://github.com/johkoenig/nextcloud-webdavbackup/issues/31) (CSR)

## Context

The app must eventually be installable via the Nextcloud App Store, which requires an app certificate signed by Nextcloud. The certificate CSR process requires
a public code repository, and publishing the repository exposes its full history and every ref.

## Decision

The repository remains private through roadmap 2. Roadmap 3 first completes the final pre-public audit over the full git history and every ref that would become
public, then publishes the repository and configures and verifies rulesets immediately after go-live, publishes an explicitly marked pre-alpha pre-release that
is never submitted to the App Store, activates CodeQL, and only then submits exactly one CSR file with the required template and a personal DCO sign-off to
`nextcloud/app-certificate-requests`. Visibility changes, ruleset execution, releases, and the external CSR submission each require explicit owner confirmation
immediately before execution. App Store releases are signed with `occ integrity:sign-app`; snapshots and pre-releases are marked as pre-releases on GitHub and
never published to the App Store.

## Consequences

- No public surface exists before the audit is closed with reproducible evidence.
- The CSR submission is only possible after the repository is public and rulesets are verified.
- The pre-alpha PoC is clearly labeled and limited; it is not an App Store release.

## Alternatives considered

Publishing before the audit was rejected: unaudited history could expose private material. Submitting the CSR before publication was rejected: the CSR pull
request must link a public code repository.
