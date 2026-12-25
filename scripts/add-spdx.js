// SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
// SPDX-License-Identifier: AGPL-3.0-or-later

// Post-build script: adds SPDX headers to built assets in js/
// Run after 'vite build' via: npm run build && node scripts/add-spdx.js

import { readFileSync, writeFileSync } from 'fs'
import { join, dirname } from 'path'
import { fileURLToPath } from 'url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const SPDX_JS = `/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */
`
const SPDX_CSS = `/*
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */
`

for (const [file, header] of [
  ['js/webdavbackup-settings.js', SPDX_JS],
  ['js/webdavbackup-settings.css', SPDX_CSS],
]) {
  const path = join(root, file)
  const content = readFileSync(path, 'utf-8')
  if (!content.includes('SPDX-License-Identifier')) {
    writeFileSync(path, header + content)
    console.log(`Added SPDX header to ${file}`)
  } else {
    console.log(`SPDX header already present in ${file}`)
  }
}
