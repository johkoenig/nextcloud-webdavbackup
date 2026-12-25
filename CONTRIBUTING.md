<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Contributing

See [AGENTS.md](AGENTS.md) for the working rules of this repository. Shared conventions are collected in
[johkoenig/engineering-guidelines](https://github.com/johkoenig/engineering-guidelines), pinned via `.guidelines-version`.

- Issues and pull requests in English, synthetic data only.
- Conventional Commits with a mandatory scope for every commit message; CI lints them.
- Every issue carries one native type (`Bug`, `Feature`, `Task`) and at least one type label; the `issue.yaml` triage bot labels incomplete issues with
  `needs-triage`, and pull request labels are validated blocking in CI (EG-GIT-17).
- Rule conflicts are escalated in an issue instead of being resolved silently; the owner decides when the instruction hierarchy does not resolve them.
- Enable the pre-commit SPDX header check locally: `git config core.hooksPath .githooks`.

## Testing requirements

- **Tests are built together with the code, not retrofitted.** Every code change ships with the tests that verify its behavior. A commit without accompanying
  tests is considered incomplete.
- **Unit tests** cover business logic in isolation (PHP classes, helper functions).
- **Integration tests** exercise real Nextcloud services (`IAppConfig`, `IHasher`, etc.) against a server checkout.
- **E2E tests (Playwright)** are mandatory for graphical user interfaces (admin panels, settings pages, frontend components). They cover the full flow: browser
  → frontend JavaScript → API → backend. Unit tests alone are never sufficient for UI changes.
- **Functionality must be verified before the PR is created.** All relevant test suites (unit, integration, E2E where applicable) must pass locally or in CI
  before opening a pull request. Do not open a PR with failing or missing tests.

## AI-assisted contributions

AI-assisted coding is welcome, but the guidelines apply without exception. This repository aligns with the
[Nextcloud AI Contribution Policy](https://github.com/nextcloud/.github/blob/master/AI_POLICY.md) — see [AGENTS.md](AGENTS.md#ai-assisted-contributions) for the
full rules. In brief:

- **Attribution (EG-GIT-21):** when the human developer is the Author, an `Assisted-by: <model>` line names the model; when the AI tool is the Author, the human
  operator is credited via `Co-Authored-By: <Name> <Email>` followed by an `AI: <model>` line. CI checks the attribution with `tools/check_ai_attribution.py`.
- **Code comments** document the code, not the AI process. AI assistance is recorded in the commit, never in code comments.
- **DCO sign-offs** (`Signed-off-by`) must come from a human, never from an AI agent.
- **Human accountability:** a human must always appear in the commit and the pull request and carries responsibility for everything submitted.
- **Licensing:** contributors must ensure AI-generated code contains no material from sources incompatible with AGPL-3.0-or-later.
