// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors

import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../../src/App.vue'

const api = vi.hoisted(() => ({
	getSettingsStatus: vi.fn(),
	setAccountPassword: vi.fn(),
	generateAccountPassword: vi.fn(),
	settingsErrorMessage: (error, fallback) => error?.response?.data?.message ?? fallback,
}))

vi.mock('../../src/settingsApi.js', () => api)
vi.mock('@nextcloud/l10n', () => ({
	translate: (_app, text) => text,
}))
vi.mock('@nextcloud/router', () => ({
	generateUrl: (path) => `/index.php${path}`,
}))
vi.mock('@nextcloud/vue/components/NcButton', () => ({
	default: {
		props: {
			disabled: { type: Boolean, default: false },
			type: { type: String, default: 'button' },
		},
		emits: ['click'],
		template: '<button :disabled="disabled" :type="type" @click="$emit(\'click\')"><slot /></button>',
	},
}))
vi.mock('@nextcloud/vue/components/NcNoteCard', () => ({
	default: { template: '<div><slot /></div>' },
}))
vi.mock('@nextcloud/vue/components/NcTextField', () => ({
	default: {
		props: {
			id: { type: String, required: true },
			modelValue: { type: String, default: '' },
			disabled: { type: Boolean, default: false },
		},
		emits: ['update:modelValue'],
		template: '<input :id="id" :value="modelValue" :disabled="disabled" @input="$emit(\'update:modelValue\', $event.target.value)" />',
	},
}))

function mountApp() {
	return mount(App)
}

async function mountReady() {
	const wrapper = mountApp()
	await flushPromises()
	return wrapper
}

describe('admin settings component', () => {
	beforeEach(() => {
		api.getSettingsStatus.mockReset()
		api.setAccountPassword.mockReset()
		api.generateAccountPassword.mockReset()
		api.getSettingsStatus.mockResolvedValue({
			handle: 'backup',
			hasPassword: false,
			windowsCompatibility: null,
		})
	})

	it('loads and renders the account status', async () => {
		const wrapper = await mountReady()

		expect(wrapper.get('[data-testid="account-handle"]').text()).toBe('backup')
		expect(wrapper.get('[data-testid="account-status"]').text()).toBe('No password set yet')
	})

	it('rejects passwords shorter than 16 characters without a request', async () => {
		const wrapper = await mountReady()
		await wrapper.get('#webdavbackup-password').setValue('short')
		await wrapper.get('form').trigger('submit')

		expect(api.setAccountPassword).not.toHaveBeenCalled()
		expect(wrapper.get('[role="alert"]').text()).toContain('16 characters')
	})

	it('sets a password and shows the one-time secret and success state', async () => {
		api.setAccountPassword.mockResolvedValue({ handle: 'backup', password: 'synthetic-secret' }) // secrets-scan: allow (synthetic fixture)
		const wrapper = await mountReady()
		await wrapper.get('#webdavbackup-password').setValue('synthetic-password')
		await wrapper.get('form').trigger('submit')
		await flushPromises()

		expect(api.setAccountPassword).toHaveBeenCalledWith('synthetic-password')
		expect(wrapper.get('[data-testid="one-time-secret"]').text()).toBe('synthetic-secret')
		expect(wrapper.get('[role="status"]').text()).toContain('Password updated')
		expect(wrapper.get('[data-testid="account-status"]').text()).toBe('Password is set')
	})

	it('generates a password and renders the secret transition', async () => {
		api.generateAccountPassword.mockResolvedValue({ handle: 'backup', password: 'synthetic-generated' }) // secrets-scan: allow (synthetic fixture)
		const wrapper = await mountReady()
		await wrapper.get('[data-testid="generate-password"]').trigger('click')
		await flushPromises()

		expect(api.generateAccountPassword).toHaveBeenCalledOnce()
		expect(wrapper.get('[data-testid="one-time-secret"]').text()).toBe('synthetic-generated')
		expect(wrapper.get('[role="status"]').text()).toContain('Password generated')
	})

	it('renders server and request errors', async () => {
		api.setAccountPassword.mockRejectedValue({ response: { data: { message: 'synthetic error' } } })
		const wrapper = await mountReady()
		await wrapper.get('#webdavbackup-password').setValue('synthetic-password')
		await wrapper.get('form').trigger('submit')
		await flushPromises()

		expect(wrapper.get('[role="alert"]').text()).toBe('synthetic error')
		expect(wrapper.find('[data-testid="one-time-secret"]').exists()).toBe(false)
	})

	it('prevents duplicate actions while busy', async () => {
		let resolveRequest
		api.setAccountPassword.mockReturnValue(new Promise((resolve) => {
			resolveRequest = resolve
		}))
		const wrapper = await mountReady()
		await wrapper.get('#webdavbackup-password').setValue('synthetic-password')
		await wrapper.get('form').trigger('submit')
		await wrapper.get('form').trigger('submit')

		expect(api.setAccountPassword).toHaveBeenCalledOnce()
		resolveRequest({ handle: 'backup', password: 'synthetic-secret' }) // secrets-scan: allow (synthetic fixture)
		await flushPromises()
	})

	it('clears stale secrets and errors when a new action starts', async () => {
		api.generateAccountPassword.mockResolvedValueOnce({ handle: 'backup', password: 'synthetic-old' }) // secrets-scan: allow (synthetic fixture)
		const wrapper = await mountReady()
		await wrapper.get('[data-testid="generate-password"]').trigger('click')
		await flushPromises()
		expect(wrapper.find('[data-testid="one-time-secret"]').exists()).toBe(true)

		let resolveRequest
		api.setAccountPassword.mockReturnValueOnce(new Promise((resolve) => {
			resolveRequest = resolve
		}))
		await wrapper.get('#webdavbackup-password').setValue('synthetic-password')
		await wrapper.get('form').trigger('submit')

		expect(wrapper.find('[data-testid="one-time-secret"]').exists()).toBe(false)
		expect(wrapper.find('[role="status"]').exists()).toBe(false)
		resolveRequest({ handle: 'backup', password: 'synthetic-new' }) // secrets-scan: allow (synthetic fixture)
		await flushPromises()
	})
})
