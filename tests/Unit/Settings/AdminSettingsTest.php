<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Tests\Unit\Settings;

use OCA\WebdavBackup\Settings\AdminSettings;
use PHPUnit\Framework\TestCase;

final class AdminSettingsTest extends TestCase {
	public function testGetSection(): void {
		$settings = new AdminSettings();
		self::assertSame('webdavbackup', $settings->getSection());
	}

	public function testGetPriority(): void {
		$settings = new AdminSettings();
		$priority = $settings->getPriority();
		self::assertGreaterThanOrEqual(0, $priority);
		self::assertLessThanOrEqual(100, $priority);
	}
}
