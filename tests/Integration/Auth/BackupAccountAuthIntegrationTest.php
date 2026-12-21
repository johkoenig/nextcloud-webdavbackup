<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Tests\Integration\Auth;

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
    private IAppConfig $config;
    private IHasher $hasher;
    private BackupAccountAuth $auth;
    private BasicAuthParser $parser;

    protected function setUp(): void {
        $this->config = Server::get(IAppConfig::class);
        $this->hasher = Server::get(IHasher::class);
        $this->auth = new BackupAccountAuth($this->config, $this->hasher);
        $this->parser = new BasicAuthParser();

        // Clean slate: remove any leftover config from previous runs.
        $this->config->deleteAppConfig(Application::APP_ID, BackupAccountAuth::CONFIG_KEY_HANDLE);
        $this->config->deleteAppConfig(Application::APP_ID, BackupAccountAuth::CONFIG_KEY_PASSWORD_HASH);
    }

    protected function tearDown(): void {
        $this->config->deleteAppConfig(Application::APP_ID, BackupAccountAuth::CONFIG_KEY_HANDLE);
        $this->config->deleteAppConfig(Application::APP_ID, BackupAccountAuth::CONFIG_KEY_PASSWORD_HASH);
    }

    public function testVerifyFailsWhenNoConfigIsSet(): void {
        $credentials = new BasicCredentials('any-handle', 'any-password');
        self::assertFalse($this->auth->verify($credentials));
    }

    public function testVerifySucceedsWithCorrectCredentials(): void {
        $handle = 'integration-test-handle';
        $password = 'integration-test-password';
        $hash = $this->hasher->hash($password);

        $this->config->setAppValue(Application::APP_ID, BackupAccountAuth::CONFIG_KEY_HANDLE, $handle);
        $this->config->setAppValue(Application::APP_ID, BackupAccountAuth::CONFIG_KEY_PASSWORD_HASH, $hash);

        $credentials = new BasicCredentials($handle, $password);
        self::assertTrue($this->auth->verify($credentials));
    }

    public function testVerifyFailsWithWrongPassword(): void {
        $handle = 'integration-test-handle';
        $password = 'integration-test-password';
        $hash = $this->hasher->hash($password);

        $this->config->setAppValue(Application::APP_ID, BackupAccountAuth::CONFIG_KEY_HANDLE, $handle);
        $this->config->setAppValue(Application::APP_ID, BackupAccountAuth::CONFIG_KEY_PASSWORD_HASH, $hash);

        $credentials = new BasicCredentials($handle, 'wrong-password');
        self::assertFalse($this->auth->verify($credentials));
    }

    public function testVerifyFailsWithWrongHandle(): void {
        $handle = 'integration-test-handle';
        $password = 'integration-test-password';
        $hash = $this->hasher->hash($password);

        $this->config->setAppValue(Application::APP_ID, BackupAccountAuth::CONFIG_KEY_HANDLE, $handle);
        $this->config->setAppValue(Application::APP_ID, BackupAccountAuth::CONFIG_KEY_PASSWORD_HASH, $hash);

        $credentials = new BasicCredentials('wrong-handle', $password);
        self::assertFalse($this->auth->verify($credentials));
    }

    public function testParserAndAuthWorkTogether(): void {
        $handle = 'integration-test-handle';
        $password = 'integration-test-password';
        $hash = $this->hasher->hash($password);

        $this->config->setAppValue(Application::APP_ID, BackupAccountAuth::CONFIG_KEY_HANDLE, $handle);
        $this->config->setAppValue(Application::APP_ID, BackupAccountAuth::CONFIG_KEY_PASSWORD_HASH, $hash);

        $header = 'Basic ' . base64_encode($handle . ':' . $password);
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
