// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors

// Commit message rules per EG-DEV-10. Only the machine-checkable
// parts are encoded here; imperative mood remains a review responsibility.
export default {
  rules: {
    'type-enum': [
      2,
      'always',
      ['feat', 'fix', 'docs', 'style', 'refactor', 'perf', 'test', 'build', 'ci', 'chore', 'revert'],
    ],
    'type-empty': [2, 'never'],
    'scope-empty': [2, 'never'],
    'subject-empty': [2, 'never'],
    'subject-full-stop': [2, 'never', '.'],
    'header-max-length': [2, 'always', 72],
    'body-leading-blank': [2, 'always'],
  },
};
