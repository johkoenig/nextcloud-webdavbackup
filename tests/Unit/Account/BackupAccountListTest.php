<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Tests\Unit\Account;

use OCA\WebdavBackup\Account\BackupAccount;
use OCA\WebdavBackup\Account\BackupAccountList;
use OCP\IAppConfig;
use PHPUnit\Framework\TestCase;

/** Verifies account-list parsing, persistence, and lookup behavior. */
final class BackupAccountListTest extends TestCase {
	public function testListReturnsEmptyWhenConfigIsEmpty(): void {
		$config = $this->createStub(IAppConfig::class);
		$config->method('getValueString')->willReturn('');
		$list = new BackupAccountList($config);
		self::assertSame([], $list->list());
		self::assertFalse($list->hasAccounts());
	}

	public function testListReturnsEmptyWhenConfigIsInvalidJson(): void {
		$config = $this->createStub(IAppConfig::class);
		$config->method('getValueString')->willReturn('not-json{');
		$list = new BackupAccountList($config);
		self::assertSame([], $list->list());
	}

	public function testListParsesValidAccountList(): void {
		$config = $this->createStub(IAppConfig::class);
		$config->method('getValueString')->willReturn(
			json_encode([
				['handle' => 'backup', 'passwordHash' => '$2y$hash1'],
				['handle' => 'second', 'passwordHash' => '$2y$hash2'],
			], JSON_THROW_ON_ERROR),
		);
		$list = new BackupAccountList($config);
		$accounts = $list->list();
		self::assertCount(2, $accounts);
		self::assertSame('backup', $accounts[0]->handle);
		self::assertSame('$2y$hash1', $accounts[0]->passwordHash);
		self::assertSame('second', $accounts[1]->handle);
	}

	public function testListSkipsInvalidEntries(): void {
		$config = $this->createStub(IAppConfig::class);
		$config->method('getValueString')->willReturn(
			json_encode([
				['handle' => 'backup', 'passwordHash' => '$2y$hash1'],
				['handle' => '', 'passwordHash' => '$2y$hash2'],
				'not-an-array',
				['handle' => 'no-hash'],
			], JSON_THROW_ON_ERROR),
		);
		$list = new BackupAccountList($config);
		$accounts = $list->list();
		self::assertCount(1, $accounts);
		self::assertSame('backup', $accounts[0]->handle);
	}

	public function testSaveStoresJsonInConfig(): void {
		$capturedValue = null;
		$config = $this->createMock(IAppConfig::class);
		$config->expects(self::once())
			->method('setValueString')
			->with(
				'webdavbackup',
				BackupAccountList::CONFIG_KEY_ACCOUNTS,
				self::callback(static function (string $value) use (&$capturedValue): bool {
					$capturedValue = $value;
					return true;
				}),
				true,
				true,
			);
		$list = new BackupAccountList($config);
		$list->save([new BackupAccount('backup', '$2y$hash')]);
		self::assertNotNull($capturedValue);
		$decoded = json_decode($capturedValue, true);
		self::assertSame([['handle' => 'backup', 'passwordHash' => '$2y$hash']], $decoded);
	}

	public function testFindByHandleReturnsMatchingAccount(): void {
		$config = $this->createStub(IAppConfig::class);
		$config->method('getValueString')->willReturn(
			json_encode([
				['handle' => 'backup', 'passwordHash' => '$2y$hash1'],
				['handle' => 'other', 'passwordHash' => '$2y$hash2'],
			], JSON_THROW_ON_ERROR),
		);
		$list = new BackupAccountList($config);
		$found = $list->findByHandle('other');
		self::assertNotNull($found);
		self::assertSame('$2y$hash2', $found->passwordHash);
	}

	public function testFindByHandleReturnsNullForUnknownHandle(): void {
		$config = $this->createStub(IAppConfig::class);
		$config->method('getValueString')->willReturn(
			json_encode([['handle' => 'backup', 'passwordHash' => '$2y$hash1']], JSON_THROW_ON_ERROR),
		);
		$list = new BackupAccountList($config);
		self::assertNull($list->findByHandle('unknown'));
	}

	public function testSetPasswordStoresSingleM1Account(): void {
		$capturedValue = null;
		$config = $this->createMock(IAppConfig::class);
		$config->expects(self::once())
			->method('setValueString')
			->with(
				'webdavbackup',
				BackupAccountList::CONFIG_KEY_ACCOUNTS,
				self::callback(static function (string $value) use (&$capturedValue): bool {
					$capturedValue = $value;
					return true;
				}),
				true,
				true,
			);
		$list = new BackupAccountList($config);
		$account = $list->setPassword('$2y$newhash');
		self::assertSame(BackupAccountList::M1_HANDLE, $account->handle);
		self::assertSame('$2y$newhash', $account->passwordHash);
		self::assertNotNull($capturedValue);
		$decoded = json_decode($capturedValue, true);
		self::assertCount(1, $decoded);
		self::assertSame('backup', $decoded[0]['handle']);
	}

	public function testSetPasswordPreservesOtherAccounts(): void {
		$capturedValue = null;
		$config = $this->createStub(IAppConfig::class);
		$config->method('getValueString')->willReturn(
			json_encode([
				['handle' => 'backup', 'passwordHash' => '$2y$oldhash'],
				['handle' => 'second', 'passwordHash' => '$2y$otherhash'],
			], JSON_THROW_ON_ERROR),
		);
		$config->method('setValueString')->willReturnCallback(
			static function (string $app, string $key, string $value) use (&$capturedValue): bool {
				$capturedValue = $value;
				return true;
			},
		);
		$list = new BackupAccountList($config);
		$list->setPassword('$2y$newhash');
		self::assertNotNull($capturedValue);
		$decoded = json_decode($capturedValue, true);
		self::assertCount(2, $decoded);
		self::assertSame('second', $decoded[0]['handle']);
		self::assertSame('$2y$otherhash', $decoded[0]['passwordHash']);
		self::assertSame('backup', $decoded[1]['handle']);
		self::assertSame('$2y$newhash', $decoded[1]['passwordHash']);
	}

	public function testM1HandleIsBackupLowercase(): void {
		self::assertSame('backup', BackupAccountList::M1_HANDLE);
	}
}
