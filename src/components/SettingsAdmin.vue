<!--
  - SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
  -
  - SPDX-License-Identifier: AGPL-3.0-or-later
-->
<template>
	<div class="webdavbackup-settings">
		<h2>{{ t('webdavbackup', 'WebDAV Backup') }}</h2>
		<p class="settings-hint">
			{{ t('webdavbackup', 'Configure the backup account used by external backup clients to pull data from this instance.') }}
		</p>

		<div class="account-row">
			<label>{{ t('webdavbackup', 'Account handle') }}</label>
			<span class="account-handle">{{ handle }}</span>
		</div>

		<div class="account-row">
			<label>{{ t('webdavbackup', 'Status') }}</label>
			<span :class="['account-status', hasPassword ? 'is-set' : 'is-unset']">
				{{ hasPassword
					? t('webdavbackup', 'Password is set')
					: t('webdavbackup', 'No password set yet') }}
			</span>
		</div>

		<!-- One-time secret display -->
		<div v-if="revealedSecret" class="secret-display" role="alert">
			<p class="secret-warning">
				{{ t('webdavbackup', 'Copy this password now. For security reasons it is shown only once and cannot be retrieved later.') }}
			</p>
			<div class="secret-value">
				<code>{{ revealedSecret }}</code>
				<button class="button" @click="copySecret">
					{{ t('webdavbackup', 'Copy') }}
				</button>
			</div>
		</div>

		<!-- Set / rotate password form -->
		<form class="password-form" @submit.prevent="onSetPassword">
			<div class="form-row">
				<label for="webdavbackup-password">
					{{ t('webdavbackup', 'New password') }}
				</label>
				<input
					id="webdavbackup-password"
					v-model="passwordInput"
					type="password"
					:placeholder="t('webdavbackup', 'At least 16 characters')"
					autocomplete="new-password"
				>
			</div>
			<div class="form-actions">
				<button type="submit" class="button primary" :disabled="busy">
					{{ t('webdavbackup', 'Set password') }}
				</button>
				<button type="button" class="button" :disabled="busy" @click="onGeneratePassword">
					{{ t('webdavbackup', 'Generate') }}
				</button>
			</div>
		</form>

		<p v-if="errorMessage" class="error-message" role="alert">
			{{ errorMessage }}
		</p>
		<p v-if="successMessage" class="success-message" role="status">
			{{ successMessage }}
		</p>
	</div>
</template>

<script>
import axios from '@nextcloud/axios'
import { generateUrl } from '@nextcloud/router'

export default {
	name: 'SettingsAdmin',

	data() {
		return {
			handle: 'backup',
			hasPassword: false,
			passwordInput: '',
			revealedSecret: '',
			busy: false,
			errorMessage: '',
			successMessage: '',
		}
	},

	mounted() {
		this.fetchStatus()
	},

	methods: {
		async fetchStatus() {
			try {
				const response = await axios.get(generateUrl('/apps/webdavbackup/api/v1/settings/status'))
				this.handle = response.data.handle
				this.hasPassword = response.data.hasPassword
			} catch (e) {
				this.errorMessage = t('webdavbackup', 'Could not load the current status.')
			}
		},

		async onSetPassword() {
			this.errorMessage = ''
			this.successMessage = ''
			this.revealedSecret = ''
			if (this.passwordInput.length < 16) {
				this.errorMessage = t('webdavbackup', 'Password must be at least 16 characters long.')
				return
			}
			this.busy = true
			try {
				const response = await axios.put(generateUrl('/apps/webdavbackup/api/v1/settings/password'), {
					password: this.passwordInput,
				})
				this.revealedSecret = response.data.password
				this.hasPassword = true
				this.passwordInput = ''
				this.successMessage = t('webdavbackup', 'Password updated.')
			} catch (e) {
				this.errorMessage = e.response?.data?.message
					|| t('webdavbackup', 'Could not set the password.')
			} finally {
				this.busy = false
			}
		},

		async onGeneratePassword() {
			this.errorMessage = ''
			this.successMessage = ''
			this.revealedSecret = ''
			this.busy = true
			try {
				const response = await axios.post(generateUrl('/apps/webdavbackup/api/v1/settings/password/generate'))
				this.revealedSecret = response.data.password
				this.hasPassword = true
				this.successMessage = t('webdavbackup', 'New password generated.')
			} catch (e) {
				this.errorMessage = t('webdavbackup', 'Could not generate a password.')
			} finally {
				this.busy = false
			}
		},

		async copySecret() {
			try {
				await navigator.clipboard.writeText(this.revealedSecret)
				this.successMessage = t('webdavbackup', 'Copied to clipboard.')
			} catch (e) {
				this.errorMessage = t('webdavbackup', 'Copy failed; select and copy manually.')
			}
		},
	},
}
</script>

<style scoped>
.webdavbackup-settings {
	max-width: 600px;
	padding: 16px;
}

.settings-hint {
	color: var(--color-text-maxcontrast);
	margin-bottom: 24px;
}

.account-row {
	display: flex;
	align-items: center;
	gap: 12px;
	margin-bottom: 8px;
}

.account-row label {
	font-weight: bold;
	min-width: 140px;
}

.account-handle {
	font-family: monospace;
	font-size: 1.1em;
}

.account-status.is-set {
	color: var(--color-success);
}

.account-status.is-unset {
	color: var(--color-warning);
}

.secret-display {
	margin: 16px 0;
	padding: 12px;
	border: 1px solid var(--color-warning);
	border-radius: var(--border-radius-large);
	background: var(--color-background-hover);
}

.secret-warning {
	color: var(--color-warning);
	font-weight: bold;
	margin-bottom: 8px;
}

.secret-value {
	display: flex;
	align-items: center;
	gap: 8px;
}

.secret-value code {
	flex: 1;
	padding: 8px;
	background: var(--color-background-dark);
	border-radius: var(--border-radius);
	word-break: break-all;
	user-select: all;
}

.password-form {
	margin-top: 24px;
}

.form-row {
	display: flex;
	flex-direction: column;
	gap: 4px;
	margin-bottom: 12px;
}

.form-row label {
	font-weight: bold;
}

.form-row input {
	width: 100%;
	padding: 8px;
}

.form-actions {
	display: flex;
	gap: 8px;
}

.error-message {
	color: var(--color-error);
	margin-top: 12px;
}

.success-message {
	color: var(--color-success);
	margin-top: 12px;
}
</style>
