<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Tests\Integration\Controller;

use OCA\Files\Service\SettingsService as FilesSettingsService;
use OCA\WebdavBackup\Account\BackupAccountList;
use OCA\WebdavBackup\AppInfo\Application;
use OCA\WebdavBackup\Controller\SettingsController;
use OCP\AppFramework\Http;
use OCP\IAppConfig;
use OCP\IRequest;
use OCP\Security\IHasher;
use OCP\Server;
use PHPUnit\Framework\TestCase;

/**
 * Integration tests for the settings API controller against real Nextcloud
 * server services (IAppConfig, IHasher, IRequest). All data is synthetic.
 *
 * These tests exercise the controller with the real DI container services,
 * not mocks, to catch wiring and configuration-key issues that unit tests
 * with stubs would miss.
 */
final class SettingsControllerIntegrationTest extends TestCase {
    /**
     * Real Nextcloud configuration service cleared around each test.
     *
     * @var IAppConfig
     */
	private IAppConfig $config;

	/**
	 * Real Nextcloud password hasher used by the controller.
	 *
	 * @var IHasher
	 */
	private IHasher $hasher;

	/**
	 * Controller under test wired to real Nextcloud services.
	 *
	 * @var SettingsController
	 */
	private SettingsController $controller;

	/** Resolves real services and removes synthetic configuration leftovers. */
	protected function setUp(): void {
		$this->config = Server::get(IAppConfig::class);
		$this->hasher = Server::get(IHasher::class);

		// Clean slate: remove any leftover config from previous runs.
		$this->config->deleteKey(Application::APP_ID, BackupAccountList::CONFIG_KEY_ACCOUNTS);

		$request = Server::get(IRequest::class);
		$this->controller = new SettingsController(
			Application::APP_ID,
			$request,
			new BackupAccountList($this->config),
			\OCP\Server::get(\OCA\WebdavBackup\Account\PasswordPolicy::class),
			\OCP\Server::get(\OCA\WebdavBackup\Account\PasswordGenerator::class),
			$this->hasher,
			\OCP\Server::get(FilesSettingsService::class),
		);
	}

	/** Removes all synthetic account configuration after each test. */
	protected function tearDown(): void {
		$this->config->deleteKey(Application::APP_ID, BackupAccountList::CONFIG_KEY_ACCOUNTS);
	}

	public function testStatusReportsNoPasswordWhenListIsEmpty(): void {
		$response = $this->controller->status();
		self::assertSame(Http::STATUS_OK, $response->getStatus());
		$data = $response->getData();
		self::assertSame('backup', $data['handle']);
		self::assertFalse($data['hasPassword']);
	}

	public function testStatusReportsWindowsCompatibilityAsBool(): void {
		$response = $this->controller->status();
		self::assertSame(Http::STATUS_OK, $response->getStatus());
		$data = $response->getData();
		self::assertArrayHasKey('windowsCompatibility', $data);
		self::assertIsBool($data['windowsCompatibility']);
	}

	public function testStatusReportsPasswordAfterSetPassword(): void {
		// First set a password via the controller.
		$password = 'integration-test-password-16'; // secrets-scan: allow (synthetic fixture)
		$request = $this->createConfiguredMock(IRequest::class, [
			'getParam' => $password,
		]);
		$controller = new SettingsController(
			Application::APP_ID,
			$request,
			new BackupAccountList($this->config),
			\OCP\Server::get(\OCA\WebdavBackup\Account\PasswordPolicy::class),
			\OCP\Server::get(\OCA\WebdavBackup\Account\PasswordGenerator::class),
			$this->hasher,
			\OCP\Server::get(FilesSettingsService::class),
		);
		$setResponse = $controller->setPassword();
		self::assertSame(Http::STATUS_OK, $setResponse->getStatus());

		// Now status should report the password is set.
		$statusResponse = $this->controller->status();
		$data = $statusResponse->getData();
		self::assertTrue($data['hasPassword']);
	}

	public function testSetPasswordStoresHashNotPlaintext(): void {
		$password = 'integration-test-password-16'; // secrets-scan: allow (synthetic fixture)
		$request = $this->createConfiguredMock(IRequest::class, [
			'getParam' => $password,
		]);
		$controller = new SettingsController(
			Application::APP_ID,
			$request,
			new BackupAccountList($this->config),
			\OCP\Server::get(\OCA\WebdavBackup\Account\PasswordPolicy::class),
			\OCP\Server::get(\OCA\WebdavBackup\Account\PasswordGenerator::class),
			$this->hasher,
			\OCP\Server::get(FilesSettingsService::class),
		);
		$response = $controller->setPassword();
		self::assertSame(Http::STATUS_OK, $response->getStatus());

		// Verify the stored config contains a hash, not the plaintext.
		$raw = $this->config->getValueString(Application::APP_ID, BackupAccountList::CONFIG_KEY_ACCOUNTS, '', true);
		self::assertNotSame('', $raw);
		self::assertStringNotContainsString($password, $raw);
		$decoded = json_decode($raw, true);
		self::assertIsArray($decoded);
		self::assertCount(1, $decoded);
		self::assertSame('backup', $decoded[0]['handle']);
		self::assertArrayHasKey('passwordHash', $decoded[0]);
	}

	public function testGeneratePasswordProducesValidSecret(): void {
		$response = $this->controller->generatePassword();
		self::assertSame(Http::STATUS_OK, $response->getStatus());
		$data = $response->getData();
		self::assertSame('backup', $data['handle']);
		self::assertSame(32, strlen($data['password']));
		self::assertStringNotContainsString(':', $data['password']);

		// Verify the generated password works for authentication.
		$accountList = new BackupAccountList($this->config);
		$account = $accountList->findByHandle('backup');
		self::assertNotNull($account);
		self::assertTrue($this->hasher->verify($data['password'], $account->passwordHash));
	}

	public function testSetPasswordRejectsTooShortPassword(): void {
		$request = $this->createConfiguredMock(IRequest::class, [
			'getParam' => 'short',
		]);
		$controller = new SettingsController(
			Application::APP_ID,
			$request,
			new BackupAccountList($this->config),
			\OCP\Server::get(\OCA\WebdavBackup\Account\PasswordPolicy::class),
			\OCP\Server::get(\OCA\WebdavBackup\Account\PasswordGenerator::class),
			$this->hasher,
			\OCP\Server::get(FilesSettingsService::class),
		);
		$response = $controller->setPassword();
		self::assertSame(Http::STATUS_BAD_REQUEST, $response->getStatus());
	}
}
