<!--
  SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
  SPDX-License-Identifier: AGPL-3.0-or-later
-->
<template>
  <div class="webdavbackup-settings">
    <h2>{{ t('WebDAV Backup') }}</h2>
    <p class="settings-hint">{{ t('Configure the backup account used by external backup clients to pull data from this instance.') }}</p>

    <div class="account-row">
      <label>{{ t('Account handle') }}</label>
      <span class="account-handle">backup</span>
    </div>

    <div class="account-row">
      <label>{{ t('Status') }}</label>
      <span :class="['account-status', statusClass]">{{ statusText }}</span>
    </div>

    <div v-if="secret" class="secret-display" role="alert">
      <p class="secret-warning">{{ t('Copy this password now. For security reasons it is shown only once and cannot be retrieved later.') }}</p>
      <div class="secret-value">
        <code>{{ secret }}</code>
        <NcButton @click="copySecret">{{ t('Copy') }}</NcButton>
      </div>
    </div>

    <form @submit.prevent="setPassword" class="password-form">
      <div class="form-row">
        <label for="webdavbackup-password">{{ t('New password') }}</label>
        <input
          id="webdavbackup-password"
          v-model="passwordInput"
          type="password"
          :placeholder="t('At least 16 characters')"
          autocomplete="new-password"
        />
      </div>
      <div class="form-actions">
        <NcButton type="submit" variant="primary" :disabled="busy">{{ t('Set password') }}</NcButton>
        <NcButton @click="generatePassword" :disabled="busy">{{ t('Generate') }}</NcButton>
      </div>
    </form>

    <p v-if="error" class="error-message" role="alert">{{ error }}</p>
    <p v-if="success" class="success-message" role="status">{{ success }}</p>
  </div>
</template>

<script>
import { NcButton } from '@nextcloud/vue'

export default {
  name: 'App',
  components: { NcButton },
  data() {
    return {
      handle: 'backup',
      hasPassword: false,
      passwordInput: '',
      secret: '',
      error: '',
      success: '',
      busy: false,
    }
  },
  computed: {
    statusText() {
      return this.hasPassword ? this.t('Password is set') : this.t('No password set yet')
    },
    statusClass() {
      return this.hasPassword ? 'is-set' : 'is-unset'
    },
  },
  mounted() {
    this.refreshStatus()
  },
  methods: {
    t(text, vars) {
      if (window.OC && window.OC.L10N) {
        return window.OC.L10N.translate('webdavbackup', text, vars)
      }
      return text
    },
    apiUrl(path) {
      const full = '/apps/webdavbackup/api/v1/settings' + path
      if (window.OC && typeof window.OC.generateUrl === 'function') {
        return window.OC.generateUrl(full)
      }
      return full
    },
    async request(method, path, body) {
      const headers = {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        requesttoken: window.oc_requesttoken || '',
      }
      const opts = { method, headers, credentials: 'same-origin' }
      if (body !== undefined) {
        opts.body = JSON.stringify(body)
      }
      const response = await fetch(this.apiUrl(path), opts)
      const data = await response.json()
      return { ok: response.ok, status: response.status, data }
    },
    async refreshStatus() {
      try {
        const result = await this.request('GET', '/status')
        if (result.ok) {
          this.hasPassword = result.data.hasPassword
        }
      } catch {
        // Status stays as default
      }
    },
    async setPassword() {
      this.error = ''
      this.success = ''
      this.secret = ''
      if (this.passwordInput.length < 16) {
        this.error = this.t('Password must be at least 16 characters long.')
        return
      }
      this.busy = true
      try {
        const result = await this.request('PUT', '/password', { password: this.passwordInput })
        if (result.ok) {
          this.passwordInput = ''
          this.secret = result.data.password
          this.success = this.t('Password updated.')
          this.hasPassword = true
        } else {
          this.error = result.data.message || this.t('Could not set the password.')
        }
      } catch {
        this.error = this.t('Could not set the password.')
      } finally {
        this.busy = false
      }
    },
    async generatePassword() {
      this.error = ''
      this.success = ''
      this.secret = ''
      this.busy = true
      try {
        const result = await this.request('POST', '/password/generate')
        if (result.ok) {
          this.secret = result.data.password
          this.success = this.t('New password generated.')
          this.hasPassword = true
        } else {
          this.error = result.data.message || this.t('Could not generate a password.')
        }
      } catch {
        this.error = this.t('Could not generate a password.')
      } finally {
        this.busy = false
      }
    },
    async copySecret() {
      try {
        await navigator.clipboard.writeText(this.secret)
        this.success = this.t('Copied to clipboard.')
      } catch {
        this.error = this.t('Copy failed; select and copy manually.')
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
  color: var(--color-main-text);
  font-weight: bold;
}
.account-status.is-unset {
  color: var(--color-main-text);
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
  color: var(--color-main-text);
  font-weight: bold;
  margin-top: 12px;
}
</style>
