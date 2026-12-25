/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

/**
 * Admin settings page for the WebDAV Backup app (issue #91).
 *
 * Vanilla JS, no build step: the file is served directly from js/ and uses
 * the Nextcloud global objects (OC, OC.L10N) plus fetch() against the app
 * API routes. Secrets are displayed exactly once and never logged.
 */
(function () {
	'use strict'

	var APP_ID = 'webdavbackup'
	var API_BASE = '/apps/' + APP_ID + '/api/v1/settings'

	function t(text, vars) {
		if (window.OC && window.OC.L10N) {
			return window.OC.L10N.translate(APP_ID, text, vars)
		}
		return text
	}

	function apiUrl(path) {
		var full = API_BASE + path
		if (window.OC && typeof window.OC.generateUrl === 'function') {
			return window.OC.generateUrl(full)
		}
		return full
	}

	function request(method, path, body) {
		var headers = {
			'Accept': 'application/json',
			'Content-Type': 'application/json',
			'requesttoken': (window.oc_requesttoken || ''),
		}
		var opts = { method: method, headers: headers, credentials: 'same-origin' }
		if (body !== undefined) {
			opts.body = JSON.stringify(body)
		}
		return fetch(apiUrl(path), opts).then(function (response) {
			return response.json().then(function (data) {
				return { ok: response.ok, status: response.status, data: data }
			})
		})
	}

	function el(tag, className, text) {
		var node = document.createElement(tag)
		if (className) {
			node.className = className
		}
		if (text !== undefined) {
			node.textContent = text
		}
		return node
	}

	function init(root) {
		root.textContent = ''

		var heading = el('h2', '', t('WebDAV Backup'))
		var hint = el('p', 'settings-hint', t('Configure the backup account used by external backup clients to pull data from this instance.'))

		var statusLine = el('div', 'account-row')
		var statusLabel = el('label', '', t('Status'))
		var statusValue = el('span', 'account-status', t('Loading…'))
		statusLine.appendChild(statusLabel)
		statusLine.appendChild(statusValue)

		var handleLine = el('div', 'account-row')
		var handleLabel = el('label', '', t('Account handle'))
		var handleValue = el('span', 'account-handle', 'backup')
		handleLine.appendChild(handleLabel)
		handleLine.appendChild(handleValue)

		var secretBox = el('div', 'secret-display')
		secretBox.style.display = 'none'
		secretBox.setAttribute('role', 'alert')
		var secretWarning = el('p', 'secret-warning', t('Copy this password now. For security reasons it is shown only once and cannot be retrieved later.'))
		var secretRow = el('div', 'secret-value')
		var secretCode = el('code', '')
		var copyButton = el('button', 'button', t('Copy'))
		copyButton.type = 'button'
		secretRow.appendChild(secretCode)
		secretRow.appendChild(copyButton)
		secretBox.appendChild(secretWarning)
		secretBox.appendChild(secretRow)

		var form = el('form', 'password-form')
		var formRow = el('div', 'form-row')
		var pwLabel = el('label', '', t('New password'))
		pwLabel.setAttribute('for', 'webdavbackup-password')
		var pwInput = el('input', '')
		pwInput.type = 'password'
		pwInput.id = 'webdavbackup-password'
		pwInput.setAttribute('placeholder', t('At least 16 characters'))
		pwInput.setAttribute('autocomplete', 'new-password')
		formRow.appendChild(pwLabel)
		formRow.appendChild(pwInput)

		var actions = el('div', 'form-actions')
		var setButton = el('button', 'button primary', t('Set password'))
		setButton.type = 'submit'
		var genButton = el('button', 'button', t('Generate'))
		genButton.type = 'button'
		actions.appendChild(setButton)
		actions.appendChild(genButton)

		form.appendChild(formRow)
		form.appendChild(actions)

		var errorMsg = el('p', 'error-message')
		errorMsg.setAttribute('role', 'alert')
		errorMsg.style.display = 'none'
		var successMsg = el('p', 'success-message')
		successMsg.setAttribute('role', 'status')
		successMsg.style.display = 'none'

		root.appendChild(heading)
		root.appendChild(hint)
		root.appendChild(handleLine)
		root.appendChild(statusLine)
		root.appendChild(secretBox)
		root.appendChild(form)
		root.appendChild(errorMsg)
		root.appendChild(successMsg)

		function showError(message) {
			errorMsg.textContent = message
			errorMsg.style.display = ''
			successMsg.style.display = 'none'
		}

		function showSuccess(message) {
			successMsg.textContent = message
			successMsg.style.display = ''
			errorMsg.style.display = 'none'
		}

		function clearMessages() {
			errorMsg.style.display = 'none'
			successMsg.style.display = 'none'
			secretBox.style.display = 'none'
			secretCode.textContent = ''
		}

		function revealSecret(password) {
			secretCode.textContent = password
			secretBox.style.display = ''
		}

		function setBusy(busy) {
			setButton.disabled = busy
			genButton.disabled = busy
		}

		function refreshStatus() {
			request('GET', '/status').then(function (result) {
				if (result.ok) {
					handleValue.textContent = result.data.handle
					statusValue.textContent = result.data.hasPassword
						? t('Password is set')
						: t('No password set yet')
					statusValue.className = 'account-status ' + (result.data.hasPassword ? 'is-set' : 'is-unset')
				} else {
					statusValue.textContent = t('Could not load the current status.')
				}
			}).catch(function () {
				statusValue.textContent = t('Could not load the current status.')
			})
		}

		form.addEventListener('submit', function (event) {
			event.preventDefault()
			clearMessages()
			var password = pwInput.value
			if (password.length < 16) {
				showError(t('Password must be at least 16 characters long.'))
				return
			}
			setBusy(true)
			request('PUT', '/password', { password: password }).then(function (result) {
				setBusy(false)
				if (result.ok) {
					pwInput.value = ''
					revealSecret(result.data.password)
					showSuccess(t('Password updated.'))
					refreshStatus()
				} else {
					showError(result.data.message || t('Could not set the password.'))
				}
			}).catch(function () {
				setBusy(false)
				showError(t('Could not set the password.'))
			})
		})

		genButton.addEventListener('click', function () {
			clearMessages()
			setBusy(true)
			request('POST', '/password/generate').then(function (result) {
				setBusy(false)
				if (result.ok) {
					revealSecret(result.data.password)
					showSuccess(t('New password generated.'))
					refreshStatus()
				} else {
					showError(result.data.message || t('Could not generate a password.'))
				}
			}).catch(function () {
				setBusy(false)
				showError(t('Could not generate a password.'))
			})
		})

		copyButton.addEventListener('click', function () {
			var text = secretCode.textContent
			if (navigator.clipboard && navigator.clipboard.writeText) {
				navigator.clipboard.writeText(text).then(function () {
					showSuccess(t('Copied to clipboard.'))
				}).catch(function () {
					showError(t('Copy failed; select and copy manually.'))
				})
			} else {
				showError(t('Copy failed; select and copy manually.'))
			}
		})

		refreshStatus()
	}

	function boot() {
		var root = document.getElementById('webdavbackup-settings')
		if (root) {
			init(root)
		}
	}

	if (document.readyState === 'loading') {
		document.addEventListener('DOMContentLoaded', boot)
	} else {
		boot()
	}
})()
