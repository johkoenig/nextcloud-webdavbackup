// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

import { recommended } from '@nextcloud/eslint-config'

export default [
	...recommended,
	{
		rules: {
			'jsdoc/require-jsdoc': 'off',
		},
	},
	{
		files: ['**/*.vue'],
		rules: {
			'vue/first-attribute-linebreak': 'off',
		},
	},
]
