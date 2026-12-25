<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\AppInfo;

use OCA\WebdavBackup\AppInfo\Application;
use OCP\AppFramework\Bootstrap\IBootContext;
use OCP\AppFramework\Bootstrap\IRegistrationContext;
use OCP\AppFramework\IAppContainer;
use OCP\IConfig;
use PHPUnit\Framework\TestCase;
use RuntimeException;

/**
 * Unit tests for the application bootstrap class. All data is synthetic; the
 * Nextcloud server container is replaced by a minimal test double at the I/O
 * boundary, never the class under test (EG-COD-50).
 */
final class ApplicationTest extends TestCase {
    private IAppContainer $appContainer;

    protected function setUp(): void {
        $config = $this->createStub(IConfig::class);
        $config->method('getSystemValueBool')->willReturn(false);
        $this->appContainer = $this->createStub(IAppContainer::class);

        \OC::$server = new class ($config, $this->appContainer) {
            public function __construct(
                private readonly IConfig $config,
                private readonly IAppContainer $appContainer,
            ) {
            }

            public function get(string $serviceName): mixed {
                if ($serviceName === IConfig::class) {
                    return $this->config;
                }
                throw new RuntimeException('Unexpected service requested: ' . $serviceName);
            }

            public function getRegisteredAppContainer(string $appName): IAppContainer {
                return $this->appContainer;
            }
        };
    }

    public function testAppIdIsWebdavBackup(): void {
        self::assertSame('webdavbackup', Application::APP_ID);
    }

    public function testConstructorRegistersAppContainer(): void {
        $app = new Application();
        self::assertSame($this->appContainer, $app->getContainer());
    }

    public function testRegisterRunsWithoutRegistrations(): void {
        $app = new Application();
        self::assertNull($app->register($this->createStub(IRegistrationContext::class)));
    }

    public function testBootRunsWithoutRegistrations(): void {
        $app = new Application();
        self::assertNull($app->boot($this->createStub(IBootContext::class)));
    }
}
