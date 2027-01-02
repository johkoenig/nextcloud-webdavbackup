<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\Files\Service;

/*
 * Static-analysis stub for the files app settings service used by the
 * settings controller to read the Windows-compatibility state. The real class
 * lives in the files app and is not part of the nextcloud/ocp package. At
 * runtime the unit test bootstrap provides a synthetic stand-in; on a real
 * Nextcloud server the original class is present.
 */
/**
 * Static-analysis stand-in for the files app settings service.
 *
 * Runtime tests provide their own synthetic implementation.
 */
class SettingsService {

	/**
	 * Whether Nextcloud enforces Windows-compatible filenames.
	 *
	 * @return bool True when Windows-compatible filenames are enforced
	 */
	public function hasFilesWindowsSupport(): bool {
		return false;
	}
}
