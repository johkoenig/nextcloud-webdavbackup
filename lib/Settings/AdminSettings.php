<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Settings;

use OCA\WebdavBackup\AppInfo\Application;
use OCP\AppFramework\Http\TemplateResponse;
use OCP\Settings\ISettings;
use OCP\Util;

/**
 * Admin settings page hosting the backup account password workflow
 * (issue #91). The frontend is a vanilla JS file served from js/ (no build
 * step); a Vue rebuild is tracked as a follow-up.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class AdminSettings implements ISettings {
	#[\Override]
	public function getForm(): TemplateResponse {
		Util::addScript(Application::APP_ID, 'webdavbackup-settings');
		return new TemplateResponse(Application::APP_ID, 'settings/admin');
	}

	#[\Override]
	public function getSection(): string {
		return 'webdavbackup';
	}

	#[\Override]
	public function getPriority(): int {
		return 10;
	}
}
