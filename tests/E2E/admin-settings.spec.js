// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

import { expect, test } from '@playwright/test'

const adminUser = process.env.NC_ADMIN_USER ?? 'admin'
const adminPassword = process.env.NC_ADMIN_PASSWORD ?? 'admin'
// Synthetic fixture only; never use a real credential here.
const syntheticPassword = 'e2e-test-password-16-chars'

async function login(page) {
	await page.goto('/login')
	await page.locator('input[name="user"]').fill(adminUser)
	await page.locator('input[name="password"]').fill(adminPassword)
	await page.locator('input[type="submit"], button[type="submit"]').first().click()
	await page.waitForURL((url) => !url.pathname.includes('/login'))
}

test.beforeEach(async ({ page }) => {
	await login(page)
	await page.goto('/settings/admin/webdavbackup')
	await expect(page.getByTestId('account-handle')).toHaveText('backup')
})

test('renders the Nextcloud settings components and account status', async ({ page }) => {
	const settings = page.locator('.webdavbackup-settings')
	await expect(settings.getByRole('heading', { name: 'WebDAV Backup', exact: true })).toBeVisible()
	await expect(page.getByTestId('account-status')).toBeVisible()
	await expect(page.getByTestId('set-password')).toBeVisible()
	await expect(page.getByTestId('generate-password')).toBeVisible()
})

test('shows the Windows-compatibility warning when the setting is disabled', async ({ page }) => {
	// A fresh Nextcloud test instance has Windows-compatible filenames disabled
	// by default, so the warning is expected to be visible.
	const warning = page.getByTestId('windows-compatibility-warning')
	await expect(warning).toBeVisible()
	await expect(warning).toContainText('Windows-compatible filenames are not enforced')
	await expect(page.getByTestId('windows-compatibility-occ')).toHaveText(
		'occ files:windows-compatible-filenames --enable',
	)
})

test('generates a 32-character password and shows it only once', async ({ page }) => {
	await page.getByTestId('generate-password').click()
	const secret = page.getByTestId('one-time-secret')
	await expect(secret).toBeVisible()
	const value = await secret.textContent()
	expect(value).toHaveLength(32)
	expect(value).not.toContain(':')
	await expect(page.getByTestId('account-status')).toHaveText('Password is set')

	await page.reload()
	await expect(page.getByTestId('one-time-secret')).toHaveCount(0)
})

test('sets a password and clears the one-time secret on reload', async ({ page }) => {
	await page.locator('#webdavbackup-password').fill(syntheticPassword)
	await page.getByTestId('set-password').click()
	await expect(page.getByTestId('one-time-secret')).toHaveText(syntheticPassword)
	await expect(page.getByTestId('account-status')).toHaveText('Password is set')

	await page.reload()
	await expect(page.getByTestId('one-time-secret')).toHaveCount(0)
})

test('rejects a password shorter than 16 characters', async ({ page }) => {
	await page.locator('#webdavbackup-password').fill('short')
	await page.getByTestId('set-password').click()
	await expect(page.getByRole('alert')).toContainText('16 characters')
	await expect(page.getByTestId('one-time-secret')).toHaveCount(0)
})
