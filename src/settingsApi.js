// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

import axios from '@nextcloud/axios'
import { generateUrl } from '@nextcloud/router'

const settingsUrl = (path) => generateUrl(`apps/webdavbackup/api/v1/settings${path}`)

export async function getSettingsStatus() {
	const response = await axios.get(settingsUrl('/status'))
	return response.data
}

export async function setAccountPassword(password) {
	const response = await axios.put(settingsUrl('/password'), { password })
	return response.data
}

export async function generateAccountPassword() {
	const response = await axios.post(settingsUrl('/password/generate'))
	return response.data
}

export function settingsErrorMessage(error, fallback) {
	const message = error?.response?.data?.message
	if (typeof message === 'string' && message !== '') {
		return message
	}
	return fallback
}
