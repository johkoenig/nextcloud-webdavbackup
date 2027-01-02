// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

import axios from '@nextcloud/axios'
import { generateUrl } from '@nextcloud/router'

export function apiUrl(path) {
	const url = `apps/webdavbackup/api/v1/settings${path}`
	if (typeof globalThis.OC?.generateUrl === 'function') {
		return globalThis.OC.generateUrl(url)
	}
	return generateUrl(url)
}

export async function getSettingsStatus() {
	const response = await axios.get(apiUrl('/status'))
	return response.data
}

export async function setAccountPassword(password) {
	const response = await axios.put(apiUrl('/password'), { password })
	return response.data
}

export async function generateAccountPassword() {
	const response = await axios.post(apiUrl('/password/generate'))
	return response.data
}

export function settingsErrorMessage(error, fallback) {
	const message = error?.response?.data?.message
	if (typeof message === 'string' && message !== '') {
		return message
	}
	return fallback
}
