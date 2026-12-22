// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
//
// SPDX-License-Identifier: AGPL-3.0-or-later

import Vue from 'vue'
import SettingsAdmin from './components/SettingsAdmin.vue'

Vue.mixin({
	methods: {
		t(app, text, vars) {
			return window.OC.L10N.translate(app, text, vars)
		},
	},
})

export default new Vue({
	el: '#webdavbackup-settings',
	render: (h) => h(SettingsAdmin),
})
