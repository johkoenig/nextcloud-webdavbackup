<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Integration\AppInfo;

use OCA\WebdavBackup\AppId;
use OCA\WebdavBackup\AppInfo\Application;
use OCP\App\IAppManager;
use OCP\Server;
use PHPUnit\Framework\TestCase;

/**
 * Integration tests for the application bootstrap class against the real
 * Nextcloud server environment.
 */
final class ApplicationIntegrationTest extends TestCase {
    public function testAppIsRegisteredWithServer(): void {
        $appManager = Server::get(IAppManager::class);
        self::assertTrue($appManager->isInstalled(Application::APP_ID));
    }

    public function testAppCanBeLoaded(): void {
        $appManager = Server::get(IAppManager::class);
        $appManager->loadApp(Application::APP_ID);
        self::assertTrue(class_exists(Application::class));
    }

    public function testApplicationInstanceCanBeCreated(): void {
        $app = new Application();
        self::assertSame(Application::APP_ID, $app->getContainer()->getAppName());
    }

    public function testAppInfoIsReadable(): void {
        $appManager = Server::get(IAppManager::class);
        $info = $appManager->getAppInfo(Application::APP_ID);
        self::assertNotNull($info);
        self::assertSame(AppId::VALUE, $info['id']);
        self::assertSame(AppId::VALUE, Application::APP_ID);
    }
}
