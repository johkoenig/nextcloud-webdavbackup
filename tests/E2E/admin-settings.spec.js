// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
// SPDX-License-Identifier: AGPL-3.0-or-later

import { test, expect } from '@playwright/test'

// Synthetic test credentials — never real secrets.
const ADMIN_USER = process.env.NC_ADMIN_USER || 'admin'
const ADMIN_PASSWORD = process.env.NC_ADMIN_PASSWORD || 'admin'

test.describe('Admin settings panel', () => {
  test.beforeEach(async ({ page }) => {
    // Login as admin
    await page.goto('/login')
    await page.fill('input[name="user"]', ADMIN_USER)
    await page.fill('input[name="password"]', ADMIN_PASSWORD)
    await page.click('input[type="submit"]')
    await page.waitForURL('**/settings/**', { timeout: 10000 }).catch(() => {})
  })

  test('admin panel loads and shows status', async ({ page }) => {
    await page.goto('/settings/admin/webdavbackup')
    await expect(page.locator('h2:has-text("WebDAV Backup")')).toBeVisible()
    await expect(page.locator('.account-handle')).toHaveText('backup')
    // Status should show either "Password is set" or "No password set yet"
    await expect(page.locator('.account-status')).toBeVisible()
  })

  test('generate password button works', async ({ page }) => {
    await page.goto('/settings/admin/webdavbackup')
    await page.click('button:has-text("Generate")')
    // Secret should be displayed exactly once
    await expect(page.locator('.secret-value code')).toBeVisible()
    const secret = await page.locator('.secret-value code').textContent()
    expect(secret).toHaveLength(32)
    expect(secret).not.toContain(':')
    // Status should update to "Password is set"
    await expect(page.locator('.account-status')).toHaveText('Password is set')
  })

  test('set password form works', async ({ page }) => {
    await page.goto('/settings/admin/webdavbackup')
    const testPassword = 'e2e-test-password-16-chars'
    await page.fill('#webdavbackup-password', testPassword)
    await page.click('button:has-text("Set password")')
    await expect(page.locator('.secret-value code')).toBeVisible()
    await expect(page.locator('.secret-value code')).toHaveText(testPassword)
    await expect(page.locator('.success-message')).toBeVisible()
  })

  test('rejects password shorter than 16 characters', async ({ page }) => {
    await page.goto('/settings/admin/webdavbackup')
    await page.fill('#webdavbackup-password', 'short')
    await page.click('button:has-text("Set password")')
    await expect(page.locator('.error-message')).toContainText('16 characters')
  })
})
