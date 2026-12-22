<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Tests\Unit\Settings;

use OCA\WebdavBackup\Settings\AdminSection;
use OCP\IL10N;
use PHPUnit\Framework\TestCase;

final class AdminSectionTest extends TestCase {
	public function testGetID(): void {
		$l10n = $this->createStub(IL10N::class);
		$l10n->method('t')->willReturnArgument(0);
		$section = new AdminSection($l10n);
		self::assertSame('webdavbackup', $section->getID());
	}

	public function testGetName(): void {
		$l10n = $this->createStub(IL10N::class);
		$l10n->method('t')->willReturnArgument(0);
		$section = new AdminSection($l10n);
		self::assertSame('WebDAV Backup', $section->getName());
	}

	public function testGetPriority(): void {
		$l10n = $this->createStub(IL10N::class);
		$section = new AdminSection($l10n);
		$priority = $section->getPriority();
		self::assertGreaterThanOrEqual(0, $priority);
		self::assertLessThanOrEqual(99, $priority);
	}

	public function testGetIcon(): void {
		$l10n = $this->createStub(IL10N::class);
		$section = new AdminSection($l10n);
		self::assertSame('/apps/webdavbackup/img/app.svg', $section->getIcon());
	}
}
