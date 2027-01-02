// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

import { expect } from '@playwright/test'
import { Buffer } from 'node:buffer'
import { execFileSync } from 'node:child_process'

export const adminUser = process.env.NC_ADMIN_USER ?? 'admin'
export const adminPassword = process.env.NC_ADMIN_PASSWORD ?? 'admin'
// Synthetic fixtures only; never use real credentials here.
export const oldPassword = 'e2e-old-password-16-chars' // secrets-scan: allow (synthetic fixture)
export const newPassword = 'e2e-new-password-16-chars' // secrets-scan: allow (synthetic fixture)
export const syntheticPassword = 'e2e-test-password-16-chars' // secrets-scan: allow (synthetic fixture)

const statusPath = '/api/v1/settings/status'
const passwordPath = '/api/v1/settings/password'
const generatePath = '/api/v1/settings/password/generate'

/** Restore the documented synthetic account baseline through the real config API. */
export function resetSyntheticAccount() {
	const serverRoot = process.env.E2E_SERVER_ROOT
	if (!serverRoot) {
		throw new Error('E2E_SERVER_ROOT must point to the disposable Nextcloud server')
	}
	for (const key of ['accounts', 'exposed_home_users']) {
		execFileSync('php', ['occ', 'config:app:delete', 'webdavbackup', key], {
			cwd: serverRoot,
			stdio: 'pipe',
		})
	}
}

/** Log in through the NC 34/35 form and fail loudly on an unexpected landing page. */
export async function login(page, user = adminUser, password = adminPassword) {
	const response = await page.goto('/login')
	expect(response?.ok()).toBeTruthy()
	await page.locator('#user').fill(user)
	await page.locator('#password').fill(password)
	await page.locator('#password').press('Enter')
	await page.waitForURL((url) => !url.pathname.includes('/login'), { timeout: 15_000 })
	await expect(page.locator('#user')).toHaveCount(0)
}

/** Open the settings page and assert the real status response and account handle. */
export async function openSettings(page, { reload = false } = {}) {
	const responsePromise = page.waitForResponse(
		(response) => response.url().includes(statusPath) && response.request().method() === 'GET',
	)
	if (reload) {
		await page.reload()
	} else {
		await page.goto('/settings/admin/webdavbackup')
	}
	const response = await responsePromise
	expect(response.status()).toBe(200)
	const status = await response.json()
	expect(status).toMatchObject({ handle: 'backup' })
	await expect(page.getByTestId('account-handle')).toHaveText('backup')
	return status
}

/** Set a password through the UI and assert both the API result and visible state. */
export async function setPassword(page, password) {
	const responsePromise = page.waitForResponse(
		(response) => response.url().includes(passwordPath) && response.request().method() === 'PUT',
	)
	await page.locator('#webdavbackup-password').fill(password)
	await page.getByTestId('set-password').click()
	const response = await responsePromise
	expect(response.status()).toBe(200)
	const result = await response.json()
	expect(result).toMatchObject({ handle: 'backup', password })
	await expect(page.getByTestId('one-time-secret')).toHaveText(password)
	await expect(page.getByTestId('account-status')).toHaveClass(/is-set/)
	return result
}

/** Generate a password through the UI and assert both API and visible secret. */
export async function generatePassword(page) {
	const responsePromise = page.waitForResponse(
		(response) => response.url().includes(generatePath) && response.request().method() === 'POST',
	)
	await page.getByTestId('generate-password').click()
	const response = await responsePromise
	expect(response.status()).toBe(200)
	const result = await response.json()
	expect(result.handle).toBe('backup')
	expect(result.password).toHaveLength(32)
	expect(result.password).not.toContain(':')
	await expect(page.getByTestId('one-time-secret')).toHaveText(result.password)
	await expect(page.getByTestId('account-status')).toHaveClass(/is-set/)
	return result
}

/** Reload settings and prove that the one-time secret is not retrieved again. */
export async function expectSecretAbsentAfterReload(page) {
	const status = await openSettings(page, { reload: true })
	await expect(page.getByTestId('one-time-secret')).toHaveCount(0)
	return status
}

/** Encode synthetic Basic Auth credentials without logging them. */
export function basicAuth(handle, password) {
	return `Basic ${Buffer.from(`${handle}:${password}`).toString('base64')}`
}
