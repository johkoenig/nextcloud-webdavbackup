<!--
  SPDX-License-Identifier: AGPL-3.0-or-later
  SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
-->

<script setup>
import { translate } from '@nextcloud/l10n'
import { generateUrl } from '@nextcloud/router'
import { computed, onMounted, ref } from 'vue'
import NcButton from '@nextcloud/vue/components/NcButton'
import NcNoteCard from '@nextcloud/vue/components/NcNoteCard'
import NcTextField from '@nextcloud/vue/components/NcTextField'
import {
	generateAccountPassword,
	getSettingsStatus,
	setAccountPassword,
	settingsErrorMessage,
} from './settingsApi.js'

const MIN_PASSWORD_LENGTH = 16
const handle = ref('backup')
const hasPassword = ref(false)
const windowsCompatibility = ref(null)
const statusLoaded = ref(false)
const passwordInput = ref('')
const secret = ref('')
const errorMessage = ref('')
const successMessage = ref('')
const busy = ref(false)

const t = (text) => translate('webdavbackup', text)
const statusText = computed(() => {
	if (!statusLoaded.value) {
		return t('Loading…')
	}
	return hasPassword.value ? t('Password is set') : t('No password set yet')
})
const adminOverviewUrl = generateUrl('/settings/admin/overview')

function clearFeedback() {
	errorMessage.value = ''
	successMessage.value = ''
	secret.value = ''
}

async function loadStatus() {
	try {
		const status = await getSettingsStatus()
		handle.value = status.handle
		hasPassword.value = status.hasPassword
		windowsCompatibility.value = status.windowsCompatibility
		statusLoaded.value = true
	} catch (error) {
		errorMessage.value = settingsErrorMessage(error, t('Could not load the backup account status.'))
	}
}

async function setPassword() {
	if (busy.value) {
		return
	}
	clearFeedback()
	if (passwordInput.value.length < MIN_PASSWORD_LENGTH) {
		errorMessage.value = t('Password must be at least 16 characters long.')
		return
	}
	busy.value = true
	try {
		const result = await setAccountPassword(passwordInput.value)
		handle.value = result.handle
		hasPassword.value = true
		secret.value = result.password
		passwordInput.value = ''
		successMessage.value = t('Password updated. Copy it now; it will not be shown again.')
	} catch (error) {
		errorMessage.value = settingsErrorMessage(error, t('Could not set the password.'))
	} finally {
		busy.value = false
	}
}

async function generatePassword() {
	if (busy.value) {
		return
	}
	clearFeedback()
	busy.value = true
	try {
		const result = await generateAccountPassword()
		handle.value = result.handle
		hasPassword.value = true
		secret.value = result.password
		passwordInput.value = ''
		successMessage.value = t('Password generated. Copy it now; it will not be shown again.')
	} catch (error) {
		errorMessage.value = settingsErrorMessage(error, t('Could not generate a password.'))
	} finally {
		busy.value = false
	}
}

async function copySecret() {
	if (secret.value === '') {
		return
	}
	try {
		await navigator.clipboard.writeText(secret.value)
		successMessage.value = t('Copied to clipboard.')
		errorMessage.value = ''
	} catch {
		errorMessage.value = t('Copy failed; select and copy the password manually.')
	}
}

onMounted(loadStatus)
</script>

<template>
	<div class="webdavbackup-settings">
		<h2>{{ t('WebDAV Backup') }}</h2>
		<p class="settings-hint">
			{{ t('Configure the backup account used by external backup clients to pull data from this instance.') }}
		</p>

		<NcNoteCard v-if="windowsCompatibility === false"
			data-testid="windows-compatibility-warning"
			type="warning"
			class="windows-compatibility-warning">
			<p>{{ t('Windows-compatible filenames are not enforced on this Nextcloud instance.') }}</p>
			<p>
				{{ t('Users can create files with names that are invalid on Windows (for example "file:name.txt"). Such files appear in the backup tree and cause restore failures on Windows systems.') }}
			</p>
			<p>
				{{ t('Enable the setting in') }}
				<a :href="adminOverviewUrl">{{ t('Nextcloud administration settings') }}</a>
				{{ t('or run:') }}
			</p>
			<p>
				<code data-testid="windows-compatibility-occ">occ files:windows-compatible-filenames --enable</code>
			</p>
			<p>
				{{ t('To rename existing invalid files, run:') }}
				<code>occ files:sanitize-filenames</code>
			</p>
		</NcNoteCard>

		<dl class="account-details">
			<div class="account-row">
				<dt>{{ t('Account handle') }}</dt>
				<dd data-testid="account-handle" class="account-handle">
					{{ handle }}
				</dd>
			</div>
			<div class="account-row">
				<dt>{{ t('Status') }}</dt>
				<dd data-testid="account-status" class="account-status" :class="[{ 'is-set': hasPassword }]">
					{{ statusText }}
				</dd>
			</div>
		</dl>

		<section v-if="secret"
			class="secret-display"
			role="alert"
			aria-labelledby="secret-warning">
			<h3 id="secret-warning" class="secret-warning">
				{{ t('Copy this password now. For security reasons it is shown only once and cannot be retrieved later.') }}
			</h3>
			<div class="secret-value">
				<code data-testid="one-time-secret">{{ secret }}</code>
				<NcButton data-testid="copy-secret" variant="secondary" @click="copySecret">
					{{ t('Copy') }}
				</NcButton>
			</div>
		</section>

		<form class="password-form" @submit.prevent="setPassword">
			<NcTextField
				id="webdavbackup-password"
				v-model="passwordInput"
				:label="t('New password')"
				type="password"
				:placeholder="t('At least 16 characters')"
				autocomplete="new-password"
				:disabled="busy"
				required />
			<div class="form-actions">
				<NcButton data-testid="set-password"
					type="submit"
					variant="primary"
					:disabled="busy">
					{{ t('Set password') }}
				</NcButton>
				<NcButton data-testid="generate-password"
					type="button"
					variant="secondary"
					:disabled="busy"
					@click="generatePassword">
					{{ t('Generate') }}
				</NcButton>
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

<style scoped>
.webdavbackup-settings {
	max-width: 640px;
	padding: 16px;
}

.settings-hint {
	color: var(--color-text-maxcontrast);
	margin-bottom: 24px;
}

.windows-compatibility-warning {
	margin-bottom: 24px;
}

.windows-compatibility-warning p {
	margin: 0 0 8px;
}

.windows-compatibility-warning p:last-child {
	margin-bottom: 0;
}

.windows-compatibility-warning code {
	padding: 2px 6px;
	background: var(--color-background-dark);
	border-radius: var(--border-radius);
}

.account-details {
	margin: 0 0 24px;
}

.account-row {
	display: flex;
	align-items: center;
	gap: 12px;
	margin-bottom: 8px;
}

.account-row dt {
	font-weight: bold;
	min-width: 140px;
}

.account-row dd {
	margin: 0;
}

.account-handle {
	font-family: monospace;
	font-size: 1.1em;
}

.account-status.is-set {
	font-weight: bold;
}

.secret-display {
	margin: 16px 0;
	padding: 12px;
	border: 1px solid var(--color-warning);
	border-radius: var(--border-radius-large);
	background: var(--color-background-hover);
}

.secret-warning {
	color: var(--color-main-text);
	font-size: 1em;
	margin: 0 0 8px;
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
	overflow-wrap: anywhere;
	user-select: all;
}

.password-form {
	margin-top: 24px;
}

.form-actions {
	display: flex;
	gap: 8px;
	margin-top: 12px;
}

.error-message {
	color: var(--color-error);
	margin-top: 12px;
}

.success-message {
	color: var(--color-main-text);
	font-weight: bold;
	margin-top: 12px;
}
</style>
