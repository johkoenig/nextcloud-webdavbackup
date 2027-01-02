<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# Contributing

See [AGENTS.md](AGENTS.md) for the working rules of this repository. Shared conventions are collected in
[johkoenig/engineering-guidelines](https://github.com/johkoenig/engineering-guidelines), pinned via `guidelines_version` in `.eg.yaml` (ADR-0003).

Enable the pre-commit SPDX header check locally: `git config core.hooksPath .githooks`.

## Testing

Run the implemented unit, integration, real-HTTP, and admin UI suites using the authoritative
[Testing Strategy](docs/testing-strategy.md#test-pyramid-and-gate-ownership) and [Local test instance](build/test-instance/README.md) guides. They define the NC
34/35 matrix, exact-revision rules, synthetic reset model, and artifact policy.

## AI-assisted contributions

AI-assisted coding is welcome, but the guidelines apply without exception. This repository aligns with the
[Nextcloud AI Contribution Policy](https://github.com/nextcloud/.github/blob/master/AI_POLICY.md) — see [AGENTS.md](AGENTS.md#ai-assisted-contributions) for the
full rules.
