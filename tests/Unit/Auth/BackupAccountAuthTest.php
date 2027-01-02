<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Tests\Unit\Auth;

use OCA\WebdavBackup\Account\BackupAccount;
use OCA\WebdavBackup\Account\BackupAccountList;
use OCA\WebdavBackup\Auth\BasicCredentials;
use OCA\WebdavBackup\Auth\BackupAccountAuth;
use OCP\IAppConfig;
use OCP\Security\IHasher;
use PHPUnit\Framework\TestCase;

/** Verifies backup-account authentication and fail-closed credential checks. */
final class BackupAccountAuthTest extends TestCase {
    /**
     * Builds configuration containing one synthetic account-list payload.
     *
     * @param string $accountsJson JSON account list returned by the config stub
     * @return IAppConfig Config stub exposing the supplied account list
     */
	private function makeConfig(string $accountsJson): IAppConfig {
		$config = $this->createStub(IAppConfig::class);
		$config->method('getValueString')->willReturnMap([
			['webdavbackup', BackupAccountList::CONFIG_KEY_ACCOUNTS, '', true, $accountsJson],
		]);
		return $config;
	}

	public function testVerifySucceedsWithMatchingCredentials(): void {
		$config = $this->makeConfig(
			json_encode([['handle' => 'backup', 'passwordHash' => '$2y$somehash']], JSON_THROW_ON_ERROR),
		);
		$hasher = $this->createStub(IHasher::class);
		$hasher->method('verify')->willReturnCallback(
			static fn (string $password, string $hash): bool => $password === 's3cret' && $hash === '$2y$somehash',
		);

		$auth = new BackupAccountAuth(new BackupAccountList($config), $hasher);
		self::assertTrue($auth->verify(new BasicCredentials('backup', 's3cret')));
	}

	public function testVerifyFailsWithWrongHandleAfterDummyVerification(): void {
		$config = $this->makeConfig(
			json_encode([['handle' => 'backup', 'passwordHash' => '$2y$somehash']], JSON_THROW_ON_ERROR),
		);
		$hasher = $this->createMock(IHasher::class);
		$hasher->expects(self::once())->method('verify')->willReturn(false);

		$auth = new BackupAccountAuth(new BackupAccountList($config), $hasher);
		self::assertFalse($auth->verify(new BasicCredentials('other-handle', 's3cret')));
	}

	public function testVerifyFailsWhenAccountListIsEmptyAfterDummyVerification(): void {
		$config = $this->makeConfig('');
		$hasher = $this->createMock(IHasher::class);
		$hasher->expects(self::once())->method('verify')->willReturn(false);

		$auth = new BackupAccountAuth(new BackupAccountList($config), $hasher);
		self::assertFalse($auth->verify(new BasicCredentials('backup', 's3cret')));
	}

	public function testVerifyFailsWhenHasherRejectsPassword(): void {
		$config = $this->makeConfig(
			json_encode([['handle' => 'backup', 'passwordHash' => '$2y$somehash']], JSON_THROW_ON_ERROR),
		);
		$hasher = $this->createStub(IHasher::class);
		$hasher->method('verify')->willReturn(false);

		$auth = new BackupAccountAuth(new BackupAccountList($config), $hasher);
		self::assertFalse($auth->verify(new BasicCredentials('backup', 'wrong')));
	}

	public function testVerifyChecksEveryListEntry(): void {
		$config = $this->makeConfig(
			json_encode([
				['handle' => 'first', 'passwordHash' => '$2y$hash1'],
				['handle' => 'backup', 'passwordHash' => '$2y$hash2'],
			], JSON_THROW_ON_ERROR),
		);
		$hasher = $this->createStub(IHasher::class);
		$hasher->method('verify')->willReturnCallback(
			static fn (string $password, string $hash): bool => $password === 's3cret' && $hash === '$2y$hash2',
		);

		$auth = new BackupAccountAuth(new BackupAccountList($config), $hasher);
		self::assertTrue($auth->verify(new BasicCredentials('backup', 's3cret')));
		self::assertFalse($auth->verify(new BasicCredentials('first', 's3cret')));
	}

	public function testVerifyUsesDummyHashForEveryNonMatchingAccount(): void {
		$config = $this->makeConfig(
			json_encode([
				['handle' => 'first', 'passwordHash' => '$2y$hash1'],
				['handle' => 'backup', 'passwordHash' => '$2y$hash2'],
			], JSON_THROW_ON_ERROR),
		);
		$hashes = [];
		$hasher = $this->createMock(IHasher::class);
		$hasher->expects(self::exactly(2))->method('verify')->willReturnCallback(
			static function (string $password, string $hash) use (&$hashes): bool {
				$hashes[] = $hash;
				return false;
			},
		);

		$auth = new BackupAccountAuth(new BackupAccountList($config), $hasher);
		self::assertFalse($auth->verify(new BasicCredentials('other-handle', 's3cret')));
		self::assertCount(2, $hashes);
		self::assertNotContains('$2y$hash1', $hashes);
		self::assertNotContains('$2y$hash2', $hashes);
		self::assertSame($hashes[0], $hashes[1]);
	}

	public function testVerifyFailsClosedOnInvalidJsonInConfigAfterDummyVerification(): void {
		$config = $this->makeConfig('not-valid-json{');
		$hasher = $this->createMock(IHasher::class);
		$hasher->expects(self::once())->method('verify')->willReturn(false);

		$auth = new BackupAccountAuth(new BackupAccountList($config), $hasher);
		self::assertFalse($auth->verify(new BasicCredentials('backup', 's3cret')));
	}
}
