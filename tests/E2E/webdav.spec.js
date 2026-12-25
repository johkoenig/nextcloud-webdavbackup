// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
// SPDX-License-Identifier: AGPL-3.0-or-later

import { test, expect, request } from '@playwright/test'

// Synthetic test credentials — never real secrets.
const NC_URL = process.env.NC_URL || 'http://localhost:8080'
const DAV_URL = `${NC_URL}/remote.php/webdavbackup/dav/`
const BACKUP_HANDLE = 'backup'
const BACKUP_PASSWORD = process.env.BACKUP_PASSWORD || 'backup-test-password'

test.describe('WebDAV backup endpoint', () => {
  test('PROPFIND without credentials returns 401', async () => {
    const response = await request.fetch(DAV_URL, {
      method: 'PROPFIND',
      headers: { Depth: '1' },
    })
    expect(response.status()).toBe(401)
  })

  test('PROPFIND with valid credentials returns 207', async () => {
    const response = await request.fetch(DAV_URL, {
      method: 'PROPFIND',
      headers: {
        Depth: '1',
        Authorization: 'Basic ' + Buffer.from(`${BACKUP_HANDLE}:${BACKUP_PASSWORD}`).toString('base64'),
      },
    })
    expect(response.status()).toBe(207)
    const body = await response.text()
    expect(body).toContain('manifest.json')
    expect(body).toContain('files/')
  })

  test('read-only: PUT returns 403', async () => {
    const response = await request.fetch(`${DAV_URL}test.txt`, {
      method: 'PUT',
      headers: {
        Authorization: 'Basic ' + Buffer.from(`${BACKUP_HANDLE}:${BACKUP_PASSWORD}`).toString('base64'),
      },
      data: 'test content',
    })
    expect(response.status()).toBe(403)
  })

  test('read-only: DELETE returns 403', async () => {
    const response = await request.fetch(`${DAV_URL}manifest.json`, {
      method: 'DELETE',
      headers: {
        Authorization: 'Basic ' + Buffer.from(`${BACKUP_HANDLE}:${BACKUP_PASSWORD}`).toString('base64'),
      },
    })
    expect(response.status()).toBe(403)
  })

  test('global manifest has correct structure', async () => {
    const response = await request.fetch(`${DAV_URL}manifest.json`, {
      headers: {
        Authorization: 'Basic ' + Buffer.from(`${BACKUP_HANDLE}:${BACKUP_PASSWORD}`).toString('base64'),
      },
    })
    expect(response.status()).toBe(200)
    const manifest = await response.json()
    expect(manifest).toHaveProperty('version')
    expect(manifest).toHaveProperty('apps')
    expect(manifest).toHaveProperty('appCount')
    expect(manifest.apps).toContain('files')
  })
})
