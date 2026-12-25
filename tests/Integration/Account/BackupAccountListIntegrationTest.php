<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Integration\Account;

use OCA\WebdavBackup\Account\BackupAccount;
use OCA\WebdavBackup\Account\BackupAccountList;
use OCA\WebdavBackup\AppInfo\Application;
use OCP\IAppConfig;
use OCP\Server;
use PHPUnit\Framework\TestCase;

/**
 * Integration tests for the backup account list against the real Nextcloud
 * server services (IAppConfig). All data is synthetic.
 */
final class BackupAccountListIntegrationTest extends TestCase {
    /**
     * Real Nextcloud configuration service cleared around each test.
     *
     * @var IAppConfig
     */
	private IAppConfig $config;

	/**
	 * Account list under test backed by the real configuration service.
	 *
	 * @var BackupAccountList
	 */
	private BackupAccountList $list;

	/** Resolves real services and removes synthetic configuration leftovers. */
	protected function setUp(): void {
		$this->config = Server::get(IAppConfig::class);
		$this->list = new BackupAccountList($this->config);
		$this->config->deleteKey(Application::APP_ID, BackupAccountList::CONFIG_KEY_ACCOUNTS);
		$this->config->deleteKey(Application::APP_ID, 'basic_auth_handle');
		$this->config->deleteKey(Application::APP_ID, 'basic_auth_password_hash');
	}

	/** Removes all synthetic account configuration after each test. */
	protected function tearDown(): void {
		$this->config->deleteKey(Application::APP_ID, BackupAccountList::CONFIG_KEY_ACCOUNTS);
		$this->config->deleteKey(Application::APP_ID, 'basic_auth_handle');
		$this->config->deleteKey(Application::APP_ID, 'basic_auth_password_hash');
	}

	public function testListIsEmptyInitially(): void {
		self::assertSame([], $this->list->list());
		self::assertFalse($this->list->hasAccounts());
	}

	public function testSaveAndListRoundTrip(): void {
		$this->list->save([
			new BackupAccount('backup', '$2y$integrationhash'),
		]);
		$accounts = $this->list->list();
		self::assertCount(1, $accounts);
		self::assertSame('backup', $accounts[0]->handle);
		self::assertSame('$2y$integrationhash', $accounts[0]->passwordHash);
		self::assertTrue($this->list->hasAccounts());
	}

	public function testSetPasswordCreatesM1Account(): void {
		$account = $this->list->setPassword('$2y$newhash');
		self::assertSame('backup', $account->handle);
		$accounts = $this->list->list();
		self::assertCount(1, $accounts);
		self::assertSame('backup', $accounts[0]->handle);
		self::assertSame('$2y$newhash', $accounts[0]->passwordHash);
	}

	public function testSetPasswordRotatesExistingAccount(): void {
		$this->list->setPassword('$2y$oldhash');
		$this->list->setPassword('$2y$newhash');
		$accounts = $this->list->list();
		self::assertCount(1, $accounts);
		self::assertSame('$2y$newhash', $accounts[0]->passwordHash);
	}

	public function testFindByHandle(): void {
		$this->list->save([
			new BackupAccount('backup', '$2y$hash1'),
			new BackupAccount('second', '$2y$hash2'),
		]);
		self::assertNotNull($this->list->findByHandle('backup'));
		self::assertNotNull($this->list->findByHandle('second'));
		self::assertNull($this->list->findByHandle('nonexistent'));
	}

	public function testRemoveSpikeKeysDeletesLegacyConfig(): void {
		$this->config->setValueString(Application::APP_ID, 'basic_auth_handle', 'legacy-handle');
		$this->config->setValueString(Application::APP_ID, 'basic_auth_password_hash', 'legacy-hash');
		$this->list->removeSpikeKeys();
		self::assertSame('', $this->config->getValueString(Application::APP_ID, 'basic_auth_handle'));
		self::assertSame('', $this->config->getValueString(Application::APP_ID, 'basic_auth_password_hash'));
	}
}
