// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
//
// SPDX-License-Identifier: AGPL-3.0-or-later

module.exports = {
	root: true,
	env: {
		browser: true,
		es2022: true,
	},
	parserOptions: {
		ecmaVersion: 2022,
		sourceType: 'module',
	},
	extends: [
		'eslint:recommended',
		'plugin:vue/vue2-recommended',
	],
	rules: {
		'vue/multi-word-component-names': 'off',
		'vue/require-default-prop': 'off',
	},
	ignorePatterns: ['js/', 'vendor/', 'node_modules/'],
}
