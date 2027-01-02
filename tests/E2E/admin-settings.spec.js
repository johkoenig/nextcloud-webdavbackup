// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

import { expect, test } from '@playwright/test'
import {
	adminPassword,
	adminUser,
	basicAuth,
	expectSecretAbsentAfterReload,
	generatePassword,
	login,
	newPassword,
	oldPassword,
	openSettings,
	resetSyntheticAccount,
	setPassword,
	syntheticPassword,
} from './support/helpers.js'

test.beforeEach(async ({ page }) => {
	// The disposable instance disables cache_app_config in CI. Resetting both
	// keys makes every test independent of order and of earlier repetitions.
	resetSyntheticAccount()
	await login(page, adminUser, adminPassword)
})

test('renders settings and reports the unset status through API and UI', async ({ page }) => {
	const status = await openSettings(page)
	expect(status.hasPassword).toBe(false)
	expect(typeof status.windowsCompatibility).toBe('boolean')
	const settings = page.locator('.webdavbackup-settings')
	await expect(settings.locator('h2')).toBeVisible()
	await expect(page.getByTestId('account-status')).not.toHaveClass(/is-set/)
	await expect(page.getByTestId('set-password')).toBeVisible()
	await expect(page.getByTestId('generate-password')).toBeVisible()
	if (status.windowsCompatibility === false) {
		await expect(page.getByTestId('windows-compatibility-warning')).toBeVisible()
		await expect(page.getByTestId('windows-compatibility-occ')).toHaveText(
			'occ files:windows-compatible-filenames --enable',
		)
	}
})

test('sets a password, persists status, and shows the secret only once', async ({ page }) => {
	await openSettings(page)
	await setPassword(page, syntheticPassword)
	const status = await expectSecretAbsentAfterReload(page)
	expect(status.hasPassword).toBe(true)
	await expect(page.getByTestId('account-status')).toHaveClass(/is-set/)
})

test('generates a 32-character password without exposing it after reload', async ({ page }) => {
	await openSettings(page)
	await generatePassword(page)
	const status = await expectSecretAbsentAfterReload(page)
	expect(status.hasPassword).toBe(true)
	await expect(page.getByTestId('account-status')).toHaveClass(/is-set/)
})

test('rejects a short password without changing the previous account state', async ({ page }) => {
	await openSettings(page)
	await setPassword(page, syntheticPassword)
	await page.locator('#webdavbackup-password').fill('short')
	await page.getByTestId('set-password').click()
	await expect(page.getByRole('alert')).toBeVisible()
	await expect(page.getByTestId('one-time-secret')).toHaveCount(0)
	await expect(page.getByTestId('account-status')).toHaveClass(/is-set/)
	const status = await expectSecretAbsentAfterReload(page)
	expect(status.hasPassword).toBe(true)
})

test('integrates password rotation with one DAV authentication smoke', async ({ page, request }) => {
	await openSettings(page)
	await setPassword(page, oldPassword)
	await setPassword(page, newPassword)
	const propfind = {
		method: 'PROPFIND',
		headers: { Depth: '0', 'Content-Type': 'application/xml' },
		data: '<?xml version="1.0" encoding="UTF-8"?><propfind xmlns="DAV:"><allprop/></propfind>',
	}
	const newCredential = await request.fetch('/remote.php/webdavbackup/dav/', {
		...propfind,
		headers: { ...propfind.headers, Authorization: basicAuth('backup', newPassword) },
	})
	expect(newCredential.status()).toBe(207)
	const oldCredential = await request.fetch('/remote.php/webdavbackup/dav/', {
		...propfind,
		headers: { ...propfind.headers, Authorization: basicAuth('backup', oldPassword) },
	})
	expect(oldCredential.status()).toBe(401)
	expect(oldCredential.headers()['www-authenticate']).toContain('Basic')
})
