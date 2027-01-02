// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

import axios from '@nextcloud/axios'
import { generateUrl } from '@nextcloud/router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
	apiUrl,
	generateAccountPassword,
	getSettingsStatus,
	setAccountPassword,
	settingsErrorMessage,
} from '../../src/settingsApi.js'

vi.mock('@nextcloud/axios', () => ({
	default: {
		get: vi.fn(),
		put: vi.fn(),
		post: vi.fn(),
	},
}))

vi.mock('@nextcloud/router', () => ({
	generateUrl: vi.fn((path) => `/index.php/${path}`),
}))

describe('settings API', () => {
	beforeEach(() => {
		axios.get.mockReset()
		axios.put.mockReset()
		axios.post.mockReset()
		generateUrl.mockClear()
	})

	afterEach(() => {
		vi.unstubAllGlobals()
	})

	it('uses OC.generateUrl when the Nextcloud global is available', () => {
		const ocGenerateUrl = vi.fn((path) => `/oc/${path}`)
		vi.stubGlobal('OC', { generateUrl: ocGenerateUrl })

		expect(apiUrl('/status')).toBe('/oc/apps/webdavbackup/api/v1/settings/status')
		expect(ocGenerateUrl).toHaveBeenCalledWith('apps/webdavbackup/api/v1/settings/status')
		expect(generateUrl).not.toHaveBeenCalled()
	})

	it('falls back to the router URL generator without OC.generateUrl', () => {
		vi.stubGlobal('OC', undefined)

		expect(apiUrl('/status')).toBe('/index.php/apps/webdavbackup/api/v1/settings/status')
		expect(generateUrl).toHaveBeenCalledWith('apps/webdavbackup/api/v1/settings/status')
	})

	it('returns successful status, set, and generate responses', async () => {
		axios.get.mockResolvedValue({ data: { handle: 'backup', hasPassword: false } })
		axios.put.mockResolvedValue({ data: { handle: 'backup', password: 'synthetic-secret' } }) // secrets-scan: allow (synthetic fixture)
		axios.post.mockResolvedValue({ data: { handle: 'backup', password: 'synthetic-generated' } }) // secrets-scan: allow (synthetic fixture)

		await expect(getSettingsStatus()).resolves.toEqual({ handle: 'backup', hasPassword: false })
		await expect(setAccountPassword('synthetic-password')).resolves.toEqual({
			handle: 'backup',
			password: 'synthetic-secret', // secrets-scan: allow (synthetic fixture)
		})
		await expect(generateAccountPassword()).resolves.toEqual({
			handle: 'backup',
			password: 'synthetic-generated', // secrets-scan: allow (synthetic fixture)
		})
		expect(axios.get).toHaveBeenCalledWith('/index.php/apps/webdavbackup/api/v1/settings/status')
		expect(axios.put).toHaveBeenCalledWith('/index.php/apps/webdavbackup/api/v1/settings/password', {
			password: 'synthetic-password', // secrets-scan: allow (synthetic fixture)
		})
		expect(axios.post).toHaveBeenCalledWith('/index.php/apps/webdavbackup/api/v1/settings/password/generate')
	})

	it('propagates non-OK responses and network or JSON failures', async () => {
		const httpError = { response: { data: { message: 'synthetic server error' } } }
		const networkError = new Error('synthetic network failure')
		const jsonError = new Error('synthetic invalid JSON')
		axios.get.mockRejectedValue(httpError)
		axios.put.mockRejectedValue(networkError)
		axios.post.mockRejectedValue(jsonError)

		await expect(getSettingsStatus()).rejects.toBe(httpError)
		await expect(setAccountPassword('synthetic-password')).rejects.toBe(networkError)
		await expect(generateAccountPassword()).rejects.toBe(jsonError)
		expect(settingsErrorMessage(httpError, 'fallback')).toBe('synthetic server error')
		expect(settingsErrorMessage(networkError, 'fallback')).toBe('fallback')
		expect(settingsErrorMessage(jsonError, 'fallback')).toBe('fallback')
	})
})
