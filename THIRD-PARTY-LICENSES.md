<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Third-party licenses

External sources this repository draws on, listed with their licenses (EG-LIC-06).

## Engineering Guidelines tools (MIT)

The following files are copies from [johkoenig/engineering-guidelines](https://github.com/johkoenig/engineering-guidelines)
(main snapshot `550255d`), licensed under the MIT license; their SPDX headers name the original copyright holder:

- `tools/check_action_pins.py` and `tools/test_check_action_pins.py` (EG-SEC-14), verbatim
- `tools/check_changelog.py` and `tools/test_check_changelog.py` (EG-DOC-08), adapted: the version heading pattern
  accepts SemVer pre-release suffixes such as `0.1.0-alpha.1`
- `tools/check_workflow_hygiene.py` and `tools/test_check_workflow_hygiene.py` (EG-CI-03, EG-CI-06), verbatim
- `tools/check_workflow_job_names.py` and `tools/test_check_workflow_job_names.py` (EG-CI-09), verbatim
- `tools/issue_triage_bot.py` and `tools/test_issue_triage_bot.py` (EG-GIT-17), verbatim

`.github/workflows/issue.yaml` is adapted from the same repository (`.github/workflows/issue.yaml`, MIT license); the
adaptation uses this repository's pinned action SHA and the runner's preinstalled python3 instead of a setup-python step.

The MIT license text is available at [johkoenig/engineering-guidelines/LICENSE](https://github.com/johkoenig/engineering-guidelines/blob/main/LICENSE).
