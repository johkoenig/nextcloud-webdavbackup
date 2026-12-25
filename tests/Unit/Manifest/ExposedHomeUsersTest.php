<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Manifest;

use OCA\WebdavBackup\Manifest\ExposedHomeUsers;
use OCA\WebdavBackup\Manifest\InvalidExposedHomeUsersConfig;
use OCP\IAppConfig;
use PHPUnit\Framework\TestCase;

/**
 * Verifies strict exposed-home configuration parsing at the domain boundary.
 */
final class ExposedHomeUsersTest extends TestCase {
    /**
     * Creates a configuration reader with one synthetic raw value.
     *
     * @param string $json Raw exposed_home_users configuration value
     * @return ExposedHomeUsers Reader wired to a synthetic app-config stub
     */
    private function makeReader(string $json): ExposedHomeUsers {
        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueString')->willReturnMap([
            ['webdavbackup', 'exposed_home_users', '', false, $json],
        ]);
        return new ExposedHomeUsers($config);
    }

    public function testEmptyConfigurationReturnsNoUsers(): void {
        self::assertSame([], $this->makeReader('')->ids());
    }

    public function testValidListPreservesConfiguredOrder(): void {
        self::assertSame(['bob', 'alice'], $this->makeReader('["bob","alice"]')->ids());
    }

    public function testMalformedJsonFailsClosed(): void {
        $this->expectException(InvalidExposedHomeUsersConfig::class);
        $this->makeReader('{invalid')->ids();
    }

    public function testScalarJsonFailsClosed(): void {
        $this->expectException(InvalidExposedHomeUsersConfig::class);
        $this->makeReader('"alice"')->ids();
    }

    public function testObjectJsonFailsClosed(): void {
        $this->expectException(InvalidExposedHomeUsersConfig::class);
        $this->makeReader('{"user":"alice"}')->ids();
    }

    public function testNonStringEntryFailsClosed(): void {
        $this->expectException(InvalidExposedHomeUsersConfig::class);
        $this->makeReader('["alice",42]')->ids();
    }

    public function testEmptyStringEntryFailsClosed(): void {
        $this->expectException(InvalidExposedHomeUsersConfig::class);
        $this->makeReader('["alice",""]')->ids();
    }
}
