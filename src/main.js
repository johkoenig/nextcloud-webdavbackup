/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

import { createApp } from 'vue'
import App from './App.vue'

const root = document.getElementById('webdavbackup-settings')
if (root) {
  createApp(App).mount(root)
}
