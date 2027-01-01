<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# Contributing

See [AGENTS.md](AGENTS.md) for the working rules of this repository. Shared conventions are collected in
[johkoenig/engineering-guidelines](https://github.com/johkoenig/engineering-guidelines), pinned via `guidelines_version` in `.eg.yaml` (ADR-0003).

- Issues and pull requests in English, synthetic data only.
- Conventional Commits with a mandatory scope for every commit message; CI lints them.
- Every issue carries one native type (`Bug`, `Feature`, `Task`) and at least one type label. The `eg-issue-metadata.yaml` workflow marks incomplete issues with
  `needs-type` or `needs-label`; pull request metadata is validated independently and blocking in `eg-pr-metadata.yml` (EG-DEV-31).
- Rule conflicts are escalated in an issue instead of being resolved silently; the owner decides when the instruction hierarchy does not resolve them.
- Enable the pre-commit SPDX header check locally: `git config core.hooksPath .githooks`.

## AI-assisted contributions

AI-assisted coding is welcome, but the guidelines apply without exception. This repository aligns with the
[Nextcloud AI Contribution Policy](https://github.com/nextcloud/.github/blob/master/AI_POLICY.md) — see [AGENTS.md](AGENTS.md#ai-assisted-contributions) for the
full rules. In brief:

- **Attribution (EG-DEV-40):** when the human developer is the Author, crediting a known AI tool via `Co-Authored-By` is sufficient attribution (an
  `Assisted-by: <model>` or `AI: <model>` line is recommended); when the AI tool is the Author, a human operator must be credited via `Co-Authored-By`. CI
  checks the attribution with `.github/workflows/tools/check_ai_attribution.py`.
- **Code comments** document the code, not the AI process. AI assistance is recorded in the commit, never in code comments.
- **DCO sign-offs** (`Signed-off-by`) must come from a human, never from an AI agent.
- **Human accountability:** a human must always appear in the commit and the pull request and carries responsibility for everything submitted.
- **Licensing:** contributors must ensure AI-generated code contains no material from sources incompatible with AGPL-3.0-or-later.
