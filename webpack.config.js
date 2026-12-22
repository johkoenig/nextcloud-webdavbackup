// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
//
// SPDX-License-Identifier: AGPL-3.0-or-later

const path = require('path')
const webpackConfig = require('@nextcloud/webpack-vue-config')

webpackConfig.entry = {
	'webdavbackup-settings': { import: path.join(__dirname, 'src', 'settings.js') },
}

// The Nextcloud webpack config outputs to js/ by default; keep it.
module.exports = webpackConfig
