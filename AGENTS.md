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

## Project-specific branching rule

While this repository is private and the app is on a 0.x version, direct pushes to `main` are allowed. After the first stable release (or when the repo goes
public), every change goes through a pull request with passing CI and human review.
