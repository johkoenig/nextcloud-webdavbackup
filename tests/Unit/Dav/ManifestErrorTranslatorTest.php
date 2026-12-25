<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\InvalidExposedHomeUsersConfiguration;
use OCA\WebdavBackup\Dav\ManifestErrorTranslator;
use OCA\WebdavBackup\Dav\UnsupportedEncryptedContent;
use OCA\WebdavBackup\Manifest\ExposedHomeUsers;
use OCA\WebdavBackup\Manifest\InvalidExposedHomeUsersConfig;
use OCA\WebdavBackup\Manifest\ManifestGenerator;
use OCA\WebdavBackup\Manifest\UnsupportedEncryption;
use OCP\IAppConfig;
use PHPUnit\Framework\TestCase;

/**
 * Verifies domain-to-DAV exception translation and public status contracts.
 */
final class ManifestErrorTranslatorTest extends TestCase {
    /**
     * Creates an exposed-home reader with one synthetic raw value.
     *
     * @param string $json Raw exposed_home_users configuration value
     * @return ExposedHomeUsers Reader wired to a synthetic app-config stub
     */
    private function makeExposedHomeUsers(string $json): ExposedHomeUsers {
        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueString')->willReturnMap([
            ['webdavbackup', 'exposed_home_users', '', false, $json],
        ]);
        return new ExposedHomeUsers($config);
    }

    /**
     * Creates a generator whose encryption check always refuses metadata reads.
     *
     * @return ManifestGenerator Generator with per-user encryption enabled
     */
    private function makeEncryptedGenerator(): ManifestGenerator {
        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueBool')->willReturnCallback(
            static fn (string $app, string $key, bool $default = false): bool => match (true) {
                $app === 'core' && $key === 'encryption_enabled' => true,
                $app === 'encryption' && $key === 'useMasterKey' => false,
                default => $default,
            },
        );
        return new ManifestGenerator($config, 1700000000);
    }

    public function testInvalidConfigurationMapsToSanitizedHttp500(): void {
        try {
            ManifestErrorTranslator::exposedHomeUserIds($this->makeExposedHomeUsers('{invalid'));
            self::fail('Invalid configuration must not return a user list');
        } catch (InvalidExposedHomeUsersConfiguration $exception) {
            self::assertSame(500, $exception->getHTTPCode());
            self::assertSame('Invalid exposed_home_users configuration', $exception->getMessage());
            self::assertInstanceOf(InvalidExposedHomeUsersConfig::class, $exception->getPrevious());
        }
    }

    public function testDomainEncryptionFailureKeepsPublic403Contract(): void {
        try {
            ManifestErrorTranslator::app($this->makeEncryptedGenerator(), 'files', []);
            self::fail('Per-user encryption must refuse application manifests');
        } catch (UnsupportedEncryptedContent $exception) {
            self::assertSame(403, $exception->getHTTPCode());
            self::assertInstanceOf(UnsupportedEncryption::class, $exception->getPrevious());
        }
    }
}
