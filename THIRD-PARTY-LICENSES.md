<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# Third-party licenses

External sources this repository draws on, listed with their licenses (EG-LAW-21).

**Scope (owner-selected interpretation boundary):** the license inventory and the EG-LAW-21 completeness gate cover DIRECT manifest dependencies only — entries
in `requirements-ci.txt` and `composer.json` `require`/`require-dev` — and DIRECT license entries in the tables below. Transitive dependencies are intentionally
out of scope: no transitive Python lockfile is added and the inventory is not expanded to transitive packages.

## Engineering Guidelines tools (MIT)

The following files originate from [johkoenig/engineering-guidelines](https://github.com/johkoenig/engineering-guidelines) (tag `v2.0.0`), whose license is MIT.
Verbatim copies retain their original MIT SPDX headers and Engineering Guidelines contributor attribution. Adapted files and repository-owned files carry
`AGPL-3.0-or-later` and `WebDAV Backup contributors`. The original MIT copyright and permission notice is preserved in full below.

Pipeline tools in `.github/workflows/tools/`, verbatim from the template unless noted:

- `check_action_pins.py` (EG-SEC-21)
- `check_ai_attribution.py` (EG-DEV-40)
- `check_branch_name.py` (EG-DEV-21)
- `check_changelog.py` (EG-DOC-41), adapted: the version heading pattern accepts SemVer pre-release suffixes such as `0.1.0-alpha.1`
- `check_dependency_audit.py` (EG-SEC-32), adapted: the pip-audit scanner invocation and JSON flattening are retained; known-unfixed state handling is replaced
  by the shared `known_unfixed` module (strict schema validation, ecosystem+id+package+version matching, stale-entry detection, GitHub issue verification,
  fail-closed fix-availability tri-state)
- `check_eg_config.py` and `eg_config.py` (ADR-0003)
- `check_issue_metadata.py` (EG-DEV-31)
- `check_pinned_installs.py` (EG-COD-21), adapted: adds Docker image digest verification for git-tracked YAML files (plain, quoted-key, and YAML sequence forms;
  full 64-hex digest anchored at the end of the scalar); the workflow install-command and requirements-file pinning checks are unchanged
- `check_pr_issue_ref.py` (EG-DEV-30)
- `check_spdx_headers.py` (EG-LAW-11), adapted: the file classification is extended for this PHP/Nextcloud repository and unclassified tracked files are
  reported instead of silently ignored; the header validation is unchanged
- `check_strict_typing.py` (EG-COD-20)
- `check_third_party_licenses.py` (EG-LAW-21), adapted: adds composer.json parsing for PHP direct dependencies and structured Package/License/Provenance table
  evidence (nonempty license and HTTP(S) provenance required; name-only prose insufficient); the requirements-file parsing is unchanged
- `check_workflow_hygiene.py` (EG-SEC-22)
- `compact_tables.py` (EG-DOC-31)
- `issue_triage_bot.py` (EG-DEV-31)

Repository-specific tools derived from the same repository, with rule references remapped to the V2 catalog:

- `aggregate_eval.py`, `check_workflow_aggregate.py`, `check_workflow_job_names.py` (EG-DEV-50)

Repository-owned tools (AGPL-3.0-or-later, WebDAV Backup contributors):

- `check_composer_audit.py` (EG-SEC-32): Composer audit gate using the shared `known_unfixed` module for the PHP ecosystem; scanner exit codes other than 0/1
  fail closed; fix availability uses a fail-closed tri-state on the advisory `affectedVersions` constraint
- `known_unfixed.py` (EG-SEC-32): shared known-unfixed state validation for both audit gates — schema validation, matching, stale detection, GitHub issue state
  and security-label verification, and fix-availability tri-state

Root configuration, verbatim unless noted:

- `.eg.yaml` (ADR-0003), adapted: consumer comments name this repository
- `eg.schema.json` (ADR-0003)
- `known-unfixed.json` (EG-SEC-32): known-unfixed vulnerability state list shared by the pip and Composer audit gates; entries require `ecosystem`, `id`,
  `package`, `version`, `issue`, and `reason`
- `requirements-ci.txt` (EG-COD-21)

Test suite in `tests/`, from the same repository's `tests/` directory:

- `support.py`, `test_check_action_pins.py`, `test_check_ai_attribution.py`, `test_check_branch_name.py`, `test_check_changelog.py`, `test_check_eg_config.py`,
  `test_eg_config.py`, `test_check_issue_metadata.py`, `test_check_pr_issue_ref.py`, `test_check_strict_typing.py`, `test_check_workflow_hygiene.py`,
  `test_compact_tables.py`, `test_issue_triage_bot.py`, verbatim
- `test_check_dependency_audit.py` (EG-SEC-32), adapted: exercises the shared `known_unfixed` module with schema, matching, stale-detection, tri-state, and
  mocked GitHub API test cases
- `test_check_pinned_installs.py` (EG-COD-21), adapted: adds Docker image digest test cases including quoted-key, sequence-form, and trailing-junk controls
- `test_check_spdx_headers.py` (EG-LAW-11), adapted to the extended file classification of `check_spdx_headers.py`
- `test_check_third_party_licenses.py` (EG-LAW-21), adapted: adds composer.json parsing and structured table evidence test cases with negative controls

Repository-owned test suite (AGPL-3.0-or-later, WebDAV Backup contributors):

- `test_check_composer_audit.py` (EG-SEC-32): tests for the repository-owned Composer audit gate, including the scanner exit-code regression
- `test_known_unfixed.py` (EG-SEC-32): tests for the shared known-unfixed state validation module

`.github/workflows/issue.yaml` is adapted from the same repository (`.github/workflows/issue.yaml`, MIT license); the adaptation uses this repository's pinned
action SHA and the runner's preinstalled python3 instead of a setup-python step.

`.github/workflows/eg.yml` is adapted from the same repository's `template/.github/workflows/eg.yml` (MIT license). It keeps the template workflow and job names
and contains every repository-defined EG-rule check, including production-code scans. Coding-direct checks are separated into `ci.yml`, and the aggregate uses
this repository's tested `aggregate_eval.py` plus the block-style `needs:` list required by its aggregate contract check.

## PHP dependencies (Packagist)

Direct dependencies declared in `composer.json` (`require` and `require-dev`), with their licenses from `composer.lock`:

| Package | License | Provenance |
|---|---|---|
| nextcloud/ocp | AGPL-3.0-or-later | [Packagist](https://packagist.org/packages/nextcloud/ocp) |
| nikic/php-parser | BSD-3-Clause | [Packagist](https://packagist.org/packages/nikic/php-parser) |
| phpunit/phpunit | BSD-3-Clause | [Packagist](https://packagist.org/packages/phpunit/phpunit) |
| sabre/dav | BSD-3-Clause | [Packagist](https://packagist.org/packages/sabre/dav) |
| symfony/yaml | MIT | [Packagist](https://packagist.org/packages/symfony/yaml) |
| vimeo/psalm | MIT | [Packagist](https://packagist.org/packages/vimeo/psalm) |

## Python dependencies (PyPI)

Direct dependencies pinned in `requirements-ci.txt`, with their licenses from the package metadata:

| Package | License | Provenance |
|---|---|---|
| coverage | Apache-2.0 | [PyPI](https://pypi.org/project/coverage/) |
| jsonschema | MIT | [PyPI](https://pypi.org/project/jsonschema/) |
| mdformat | MIT | [PyPI](https://pypi.org/project/mdformat/) |
| mdformat-frontmatter | MIT | [PyPI](https://pypi.org/project/mdformat-frontmatter/) |
| mdformat-gfm | MIT | [PyPI](https://pypi.org/project/mdformat-gfm/) |
| mypy | MIT | [PyPI](https://pypi.org/project/mypy/) |
| pip-audit | Apache-2.0 | [PyPI](https://pypi.org/project/pip-audit/) |
| pydoclint | MIT | [PyPI](https://pypi.org/project/pydoclint/) |
| pyyaml | MIT | [PyPI](https://pypi.org/project/pyyaml/) |
| ruff | MIT | [PyPI](https://pypi.org/project/ruff/) |
| types-jsonschema | Apache-2.0 | [PyPI](https://pypi.org/project/types-jsonschema/) |
| types-PyYAML | Apache-2.0 | [PyPI](https://pypi.org/project/types-PyYAML/) |

## MIT license notice (Engineering Guidelines)

The original license text is also available at
[johkoenig/engineering-guidelines/LICENSE](https://github.com/johkoenig/engineering-guidelines/blob/main/LICENSE).

MIT License

Copyright (c) 2026 The engineering-guidelines contributors

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR
A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN
ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
