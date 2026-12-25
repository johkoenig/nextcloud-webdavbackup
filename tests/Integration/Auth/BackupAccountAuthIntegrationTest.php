<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Integration\Auth;

use OCA\WebdavBackup\Account\BackupAccountList;
use OCA\WebdavBackup\AppInfo\Application;
use OCA\WebdavBackup\Auth\BasicAuthParser;
use OCA\WebdavBackup\Auth\BasicCredentials;
use OCA\WebdavBackup\Auth\BackupAccountAuth;
use OCP\IAppConfig;
use OCP\Security\IHasher;
use OCP\Server;
use PHPUnit\Framework\TestCase;

/**
 * Integration tests for backup account authentication against the real
 * Nextcloud server services (IAppConfig, IHasher). All data is synthetic.
 */
final class BackupAccountAuthIntegrationTest extends TestCase {
    /**
     * Real Nextcloud configuration service cleared around each test.
     *
     * @var IAppConfig
     */
	private IAppConfig $config;

	/**
	 * Real Nextcloud password hasher used for synthetic credentials.
	 *
	 * @var IHasher
	 */
	private IHasher $hasher;

	/**
	 * Account list backed by the real configuration service.
	 *
	 * @var BackupAccountList
	 */
	private BackupAccountList $accountList;

	/**
	 * Authentication service under test.
	 *
	 * @var BackupAccountAuth
	 */
	private BackupAccountAuth $auth;

	/**
	 * Parser used to construct synthetic Basic credentials.
	 *
	 * @var BasicAuthParser
	 */
	private BasicAuthParser $parser;

	/** Resolves real services and removes synthetic configuration leftovers. */
	protected function setUp(): void {
		$this->config = Server::get(IAppConfig::class);
		$this->hasher = Server::get(IHasher::class);
		$this->accountList = new BackupAccountList($this->config);
		$this->auth = new BackupAccountAuth($this->accountList, $this->hasher);
		$this->parser = new BasicAuthParser();

		// Clean slate: remove any leftover config from previous runs.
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

	public function testVerifyFailsWhenNoAccountIsConfigured(): void {
		$credentials = new BasicCredentials('backup', 'any-password');
		self::assertFalse($this->auth->verify($credentials));
	}

	public function testVerifySucceedsWithCorrectCredentials(): void {
		$password = 'integration-test-password'; // secrets-scan: allow (synthetic fixture)
		$hash = $this->hasher->hash($password);
		$this->accountList->setPassword($hash);

		$credentials = new BasicCredentials('backup', $password);
		self::assertTrue($this->auth->verify($credentials));
	}

	public function testVerifyFailsWithWrongPassword(): void {
		$password = 'integration-test-password'; // secrets-scan: allow (synthetic fixture)
		$hash = $this->hasher->hash($password);
		$this->accountList->setPassword($hash);

		$credentials = new BasicCredentials('backup', 'wrong-password');
		self::assertFalse($this->auth->verify($credentials));
	}

	public function testVerifyFailsWithWrongHandle(): void {
		$password = 'integration-test-password'; // secrets-scan: allow (synthetic fixture)
		$hash = $this->hasher->hash($password);
		$this->accountList->setPassword($hash);

		$credentials = new BasicCredentials('wrong-handle', $password);
		self::assertFalse($this->auth->verify($credentials));
	}

	public function testPasswordRotationInvalidatesOldSecret(): void {
		$oldPassword = 'old-integration-password';
		$newPassword = 'new-integration-password';
		$this->accountList->setPassword($this->hasher->hash($oldPassword));
		self::assertTrue($this->auth->verify(new BasicCredentials('backup', $oldPassword)));

		$this->accountList->setPassword($this->hasher->hash($newPassword));
		self::assertFalse($this->auth->verify(new BasicCredentials('backup', $oldPassword)));
		self::assertTrue($this->auth->verify(new BasicCredentials('backup', $newPassword)));
	}

	public function testParserAndAuthWorkTogether(): void {
		$password = 'integration-test-password'; // secrets-scan: allow (synthetic fixture)
		$hash = $this->hasher->hash($password);
		$this->accountList->setPassword($hash);

		$header = 'Basic ' . base64_encode('backup:' . $password);
		$credentials = $this->parser->parse($header);

		self::assertNotNull($credentials);
		self::assertTrue($this->auth->verify($credentials));
	}

	public function testParserReturnsNullForInvalidHeader(): void {
		self::assertNull($this->parser->parse(''));
		self::assertNull($this->parser->parse('Bearer token'));
		self::assertNull($this->parser->parse('Basic ' . base64_encode('no-colon')));
		self::assertNull($this->parser->parse('Basic ' . base64_encode(':password')));
	}
}
