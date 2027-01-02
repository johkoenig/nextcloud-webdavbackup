<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Tests\Unit\Controller;

use OCA\Files\Service\SettingsService as FilesSettingsService;
use OCA\WebdavBackup\Account\BackupAccountList;
use OCA\WebdavBackup\Account\PasswordGenerator;
use OCA\WebdavBackup\Account\PasswordPolicy;
use OCA\WebdavBackup\Account\PasswordPolicyViolationException;
use OCA\WebdavBackup\Controller\SettingsController;
use OCP\AppFramework\Http;
use OCP\IAppConfig;
use OCP\IRequest;
use OCP\Security\IHasher;
use OCP\Security\ISecureRandom;
use OCP\EventDispatcher\IEventDispatcher;
use PHPUnit\Framework\TestCase;

/** Verifies settings-controller authorization and password workflows. */
final class SettingsControllerTest extends TestCase {
    /**
     * Builds a controller with injectable collaborator stubs.
     *
     * @param IAppConfig|null $config Optional configuration stub
     * @param IRequest|null $request Optional request stub
     * @param IHasher|null $hasher Optional password hasher stub
     * @param IEventDispatcher|null $dispatcher Optional event dispatcher stub
     * @param ISecureRandom|null $random Optional secure-random stub
     * @param FilesSettingsService|null $filesSettings Optional files-settings stub
     * @return SettingsController Controller wired with the supplied collaborators
     */
	private function makeController(
		?IAppConfig $config = null,
		?IRequest $request = null,
		?IHasher $hasher = null,
		?IEventDispatcher $dispatcher = null,
		?ISecureRandom $random = null,
		?FilesSettingsService $filesSettings = null,
	): SettingsController {
		$config ??= $this->createStub(IAppConfig::class);
		$request ??= $this->createStub(IRequest::class);
		$hasher ??= $this->createStub(IHasher::class);
		$dispatcher ??= $this->createStub(IEventDispatcher::class);
		$random ??= $this->createStub(ISecureRandom::class);
		$filesSettings ??= $this->createStub(FilesSettingsService::class);
		return new SettingsController(
			'webdavbackup',
			$request,
			new BackupAccountList($config),
			new PasswordPolicy($dispatcher),
			new PasswordGenerator($random),
			$hasher,
			$filesSettings,
		);
	}

	public function testStatusReportsNoPasswordWhenListIsEmpty(): void {
		$config = $this->createStub(IAppConfig::class);
		$config->method('getValueString')->willReturn('');
		$controller = $this->makeController(config: $config);
		$response = $controller->status();
		self::assertSame(Http::STATUS_OK, $response->getStatus());
		$data = $response->getData();
		self::assertSame('backup', $data['handle']);
		self::assertFalse($data['hasPassword']);
	}

	public function testStatusReportsPasswordWhenAccountExists(): void {
		$config = $this->createStub(IAppConfig::class);
		$config->method('getValueString')->willReturn(
			json_encode([['handle' => 'backup', 'passwordHash' => '$2y$x']], JSON_THROW_ON_ERROR),
		);
		$controller = $this->makeController(config: $config);
		$response = $controller->status();
		$data = $response->getData();
		self::assertTrue($data['hasPassword']);
	}

	public function testStatusDoesNotReportOtherAccountsAsBackupPassword(): void {
		$config = $this->createStub(IAppConfig::class);
		$config->method('getValueString')->willReturn(
			json_encode([['handle' => 'second', 'passwordHash' => '$2y$x']], JSON_THROW_ON_ERROR),
		);
		$controller = $this->makeController(config: $config);
		$data = $controller->status()->getData();
		self::assertSame('backup', $data['handle']);
		self::assertFalse($data['hasPassword']);
	}

	public function testStatusReportsWindowsCompatibilityEnabled(): void {
		$filesSettings = $this->createStub(FilesSettingsService::class);
		$filesSettings->method('hasFilesWindowsSupport')->willReturn(true);
		$controller = $this->makeController(filesSettings: $filesSettings);
		$data = $controller->status()->getData();
		self::assertTrue($data['windowsCompatibility']);
	}

	public function testStatusReportsWindowsCompatibilityDisabled(): void {
		$filesSettings = $this->createStub(FilesSettingsService::class);
		$filesSettings->method('hasFilesWindowsSupport')->willReturn(false);
		$controller = $this->makeController(filesSettings: $filesSettings);
		$data = $controller->status()->getData();
		self::assertFalse($data['windowsCompatibility']);
	}

	public function testSetPasswordRejectsMissingPassword(): void {
		$request = $this->createStub(IRequest::class);
		$request->method('getParam')->willReturn(null);
		$controller = $this->makeController(request: $request);
		$response = $controller->setPassword();
		self::assertSame(Http::STATUS_BAD_REQUEST, $response->getStatus());
	}

	public function testSetPasswordRejectsEmptyPassword(): void {
		$request = $this->createStub(IRequest::class);
		$request->method('getParam')->willReturn('');
		$controller = $this->makeController(request: $request);
		$response = $controller->setPassword();
		self::assertSame(Http::STATUS_BAD_REQUEST, $response->getStatus());
	}

	public function testSetPasswordRejectsNonStringPassword(): void {
		$request = $this->createStub(IRequest::class);
		$request->method('getParam')->willReturn(12345);
		$controller = $this->makeController(request: $request);
		$response = $controller->setPassword();
		self::assertSame(Http::STATUS_BAD_REQUEST, $response->getStatus());
	}

	public function testSetPasswordRejectsTooShortPassword(): void {
		$request = $this->createStub(IRequest::class);
		$request->method('getParam')->willReturn('short');
		$controller = $this->makeController(request: $request);
		$response = $controller->setPassword();
		self::assertSame(Http::STATUS_BAD_REQUEST, $response->getStatus());
		$data = $response->getData();
		self::assertStringContainsString('16', $data['message']);
	}

	public function testSetPasswordStoresHashAndReturnsSecretOnce(): void {
		$plainPassword = str_repeat('a', 16);
		$storedHash = '$2y$storedhash';
		$capturedValue = null;

		$request = $this->createStub(IRequest::class);
		$request->method('getParam')->willReturn($plainPassword);

		$config = $this->createMock(IAppConfig::class);
		$config->method('getValueString')->willReturn('');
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

		$hasher = $this->createStub(IHasher::class);
		$hasher->method('hash')->willReturn($storedHash);

		$controller = $this->makeController(config: $config, request: $request, hasher: $hasher);
		$response = $controller->setPassword();

		self::assertSame(Http::STATUS_OK, $response->getStatus());
		$data = $response->getData();
		self::assertSame('backup', $data['handle']);
		self::assertSame($plainPassword, $data['password']);

		// The stored value must contain the hash, never the plaintext.
		self::assertNotNull($capturedValue);
		self::assertStringContainsString($storedHash, $capturedValue);
		self::assertStringNotContainsString($plainPassword, $capturedValue);
	}

	public function testSetPasswordHonoursInstancePolicyRejection(): void {
		$request = $this->createStub(IRequest::class);
		$request->method('getParam')->willReturn(str_repeat('a', 16));

		$dispatcher = $this->createStub(IEventDispatcher::class);
		$dispatcher->method('dispatchTyped')->willThrowException(
			new PasswordPolicyViolationException('Instance policy rejects this password.'),
		);

		$controller = $this->makeController(request: $request, dispatcher: $dispatcher);
		$response = $controller->setPassword();
		self::assertSame(Http::STATUS_BAD_REQUEST, $response->getStatus());
	}

	public function testGeneratePasswordReturns32CharSecretWithoutColon(): void {
		$generated = 'AbCdEfGhIjKlMnOpQrStUvWxYz012345';
		$random = $this->createStub(ISecureRandom::class);
		$random->method('generate')->willReturn($generated);

		$hasher = $this->createStub(IHasher::class);
		$hasher->method('hash')->willReturn('$2y$generatedhash');

		$config = $this->createStub(IAppConfig::class);
		$config->method('getValueString')->willReturn('');

		$controller = $this->makeController(config: $config, hasher: $hasher, random: $random);
		$response = $controller->generatePassword();

		self::assertSame(Http::STATUS_OK, $response->getStatus());
		$data = $response->getData();
		self::assertSame('backup', $data['handle']);
		self::assertSame($generated, $data['password']);
		self::assertSame(32, strlen($data['password']));
		self::assertStringNotContainsString(':', $data['password']);
	}
}
