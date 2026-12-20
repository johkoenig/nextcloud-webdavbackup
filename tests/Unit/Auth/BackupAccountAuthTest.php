<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Tests\Unit\Auth;

use OCA\WebdavBackup\Auth\BasicCredentials;
use OCA\WebdavBackup\Auth\BackupAccountAuth;
use OCP\IAppConfig;
use OCP\Security\IHasher;
use PHPUnit\Framework\TestCase;

final class BackupAccountAuthTest extends TestCase {
    public function testVerifySucceedsWithMatchingCredentials(): void {
        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueString')->willReturnMap([
            ['webdavbackup', 'basic_auth_handle', '', false, 'backup-handle'],
            ['webdavbackup', 'basic_auth_password_hash', '', false, '$2y$somehash'],
        ]);
        $hasher = $this->createStub(IHasher::class);
        $hasher->method('verify')->willReturnCallback(
            static fn (string $message, string $hash): bool => $message === 's3cret' && $hash === '$2y$somehash',
        );

        $auth = new BackupAccountAuth($config, $hasher);
        self::assertTrue($auth->verify(new BasicCredentials('backup-handle', 's3cret')));
    }

    public function testVerifyFailsWithWrongHandleWithoutConsultingHasher(): void {
        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueString')->willReturnMap([
            ['webdavbackup', 'basic_auth_handle', '', false, 'backup-handle'],
            ['webdavbackup', 'basic_auth_password_hash', '', false, '$2y$somehash'],
        ]);
        $hasher = $this->createMock(IHasher::class);
        $hasher->expects(self::never())->method('verify');

        $auth = new BackupAccountAuth($config, $hasher);
        self::assertFalse($auth->verify(new BasicCredentials('other-handle', 's3cret')));
    }

    public function testVerifyFailsWhenConfigIsMissing(): void {
        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueString')->willReturn('');
        $hasher = $this->createMock(IHasher::class);
        $hasher->expects(self::never())->method('verify');

        $auth = new BackupAccountAuth($config, $hasher);
        self::assertFalse($auth->verify(new BasicCredentials('backup-handle', 's3cret')));
    }

    public function testVerifyFailsWhenHasherRejectsPassword(): void {
        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueString')->willReturnMap([
            ['webdavbackup', 'basic_auth_handle', '', false, 'backup-handle'],
            ['webdavbackup', 'basic_auth_password_hash', '', false, '$2y$somehash'],
        ]);
        $hasher = $this->createStub(IHasher::class);
        $hasher->method('verify')->willReturn(false);

        $auth = new BackupAccountAuth($config, $hasher);
        self::assertFalse($auth->verify(new BasicCredentials('backup-handle', 'wrong')));
    }
}
