<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Account;

use OCA\WebdavBackup\Account\BackupAccount;
use PHPUnit\Framework\TestCase;

/** Verifies the immutable backup-account value object contract. */
final class BackupAccountTest extends TestCase {
	public function testToArrayRoundTrip(): void {
		$account = new BackupAccount('backup', '$2y$somehash');
		$array = $account->toArray();
		self::assertSame(['handle' => 'backup', 'passwordHash' => '$2y$somehash'], $array);
		$restored = BackupAccount::fromArray($array);
		self::assertNotNull($restored);
		self::assertSame('backup', $restored->handle);
		self::assertSame('$2y$somehash', $restored->passwordHash);
	}

	public function testFromArrayReturnsNullForMissingHandle(): void {
		self::assertNull(BackupAccount::fromArray(['passwordHash' => '$2y$x']));
	}

	public function testFromArrayReturnsNullForEmptyHandle(): void {
		self::assertNull(BackupAccount::fromArray(['handle' => '', 'passwordHash' => '$2y$x']));
	}

	public function testFromArrayReturnsNullForMissingHash(): void {
		self::assertNull(BackupAccount::fromArray(['handle' => 'backup']));
	}

	public function testFromArrayReturnsNullForEmptyHash(): void {
		self::assertNull(BackupAccount::fromArray(['handle' => 'backup', 'passwordHash' => '']));
	}

	public function testFromArrayReturnsNullForNonStringValues(): void {
		self::assertNull(BackupAccount::fromArray(['handle' => 123, 'passwordHash' => '$2y$x']));
		self::assertNull(BackupAccount::fromArray(['handle' => 'backup', 'passwordHash' => 456]));
	}
}
