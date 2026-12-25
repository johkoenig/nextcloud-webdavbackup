<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Settings;

use OCA\WebdavBackup\Settings\AdminSection;
use OCP\IL10N;
use OCP\IURLGenerator;
use PHPUnit\Framework\TestCase;

/** Verifies admin-section identity, localization, priority, and icon URL. */
final class AdminSectionTest extends TestCase {
	/**
	 * Builds a section with deterministic localization and URL stubs.
	 *
	 * @return AdminSection Section ready for metadata assertions
	 */
	private function makeSection(): AdminSection {
		$l10n = $this->createStub(IL10N::class);
		$l10n->method('t')->willReturnArgument(0);
		$urlGenerator = $this->createStub(IURLGenerator::class);
		$urlGenerator->method('imagePath')->willReturn('/apps/webdavbackup/img/app.svg');
		return new AdminSection($l10n, $urlGenerator);
	}

	public function testGetID(): void {
		self::assertSame('webdavbackup', $this->makeSection()->getID());
	}

	public function testGetName(): void {
		self::assertSame('WebDAV Backup', $this->makeSection()->getName());
	}

	public function testGetPriority(): void {
		$priority = $this->makeSection()->getPriority();
		self::assertGreaterThanOrEqual(0, $priority);
		self::assertLessThanOrEqual(99, $priority);
	}

	public function testGetIcon(): void {
		self::assertSame('/apps/webdavbackup/img/app.svg', $this->makeSection()->getIcon());
	}
}
