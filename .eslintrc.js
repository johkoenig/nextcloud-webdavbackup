// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
//
// SPDX-License-Identifier: AGPL-3.0-or-later

module.exports = {
	extends: ['@nextcloud/eslint-config'],
	parserOptions: {
		ecmaVersion: 2022,
		sourceType: 'module',
	},
	env: {
		browser: true,
		es2022: true,
	},
	rules: {
		'vue/multi-word-component-names': 'off',
	},
	ignorePatterns: ['js/', 'vendor/', 'node_modules/'],
}
