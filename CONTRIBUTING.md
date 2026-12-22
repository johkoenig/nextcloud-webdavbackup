<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Contributing

See [AGENTS.md](AGENTS.md) for the working rules of this repository. Shared conventions are collected in
[johkoenig/engineering-guidelines](https://github.com/johkoenig/engineering-guidelines), pinned via `.guidelines-version`.

- Issues and pull requests in English, synthetic data only.
- Conventional Commits with a mandatory scope for every commit message; CI lints them.
- Every issue carries one native type (`Bug`, `Feature`, `Task`) and at least one type label; the issue-metadata workflow validates both layers (EG-GIT-17).
- Rule conflicts are escalated in an issue instead of being resolved silently; the owner decides when the instruction hierarchy does not resolve them.
- Enable the pre-commit SPDX header check locally: `git config core.hooksPath .githooks`.

## AI-assisted contributions

AI-assisted coding is welcome, but the guidelines apply without exception. Commits with AI assistance follow EG-GIT-21: the Author is git metadata only, never a
message line; either the human developer or the AI tool is the Author and the other party is credited via `Co-Authored-By: <Name> <Email>`, followed directly by
an `AI: <model>` line naming the specific model. Without AI assistance no authorship trailers are added. CI checks the attribution with
`tools/check_ai_attribution.py`.

This repository interacts with Nextcloud community repositories (for example `nextcloud/app-certificate-requests`), which require AI-assisted contributions to
follow the [Nextcloud AI Contribution Policy](https://github.com/nextcloud/.github/blob/master/AI_POLICY.md). The obligations relevant here: AI-generated content
must be declared, DCO sign-offs (`Signed-off-by`) must come from a human, and coding assistants must follow this repository's own rules. The policy text stays in
its authoritative Nextcloud location; this document only references it.
