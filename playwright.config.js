// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
	testDir: './tests/E2E',
	fullyParallel: false,
	workers: 1,
	forbidOnly: !!process.env.CI,
	retries: 0,
	reporter: process.env.CI ? 'github' : 'list',
	use: {
		baseURL: process.env.NC_URL ?? 'http://127.0.0.1:8080',
		...devices['Desktop Chrome'],
		// Do not write secrets into traces or screenshots.
		trace: 'off',
		screenshot: 'off',
		video: 'off',
	},
	projects: [
		{
			name: 'chromium',
			use: { ...devices['Desktop Chrome'] },
		},
	],
})
