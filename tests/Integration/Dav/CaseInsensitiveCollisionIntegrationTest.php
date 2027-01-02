<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Tests\Integration\Dav;

use OCA\WebdavBackup\AppId;
use OCA\WebdavBackup\Dav\BackupRootCollection;
use OCA\WebdavBackup\Dav\DavInvoker;
use OCA\WebdavBackup\Manifest\ExposedHomeUsers;
use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IUser;
use OCP\IUserManager;
use OCP\Server;
use PHPUnit\Framework\TestCase;
use Sabre\DAV\Server as SabreServer;
use Sabre\HTTP\Request as SabreRequest;

/**
 * Integration test for the fail-closed case-insensitive collision contract
 * (ADR-0012, issue #96) against the real Nextcloud server services and the
 * real app DAV tree. All data is synthetic and cleaned up after each test.
 */
final class CaseInsensitiveCollisionIntegrationTest extends TestCase {
    /** Synthetic user ID used for the collision fixture. */
    private const string TEST_UID = 'collision-test-user';

    /**
     * Real Nextcloud configuration service.
     *
     * @var IAppConfig
     */
    private IAppConfig $config;

    /**
     * Real Nextcloud root folder service.
     *
     * @var IRootFolder
     */
    private IRootFolder $rootFolder;

    /**
     * Real Nextcloud user manager.
     *
     * @var IUserManager
     */
    private IUserManager $userManager;

    /** Resolves real services and removes synthetic leftovers from previous runs. */
    protected function setUp(): void {
        $this->config = Server::get(IAppConfig::class);
        $this->rootFolder = Server::get(IRootFolder::class);
        $this->userManager = Server::get(IUserManager::class);

        $leftover = $this->userManager->get(self::TEST_UID);
        if ($leftover instanceof IUser) {
            $leftover->delete();
        }
        $this->config->deleteKey(AppId::VALUE, ExposedHomeUsers::CONFIG_KEY);
    }

    /** Removes the synthetic user and configuration after each test. */
    protected function tearDown(): void {
        $this->config->deleteKey(AppId::VALUE, ExposedHomeUsers::CONFIG_KEY);
        $user = $this->userManager->get(self::TEST_UID);
        if ($user instanceof IUser) {
            $user->delete();
        }
    }

    public function testPropfindFailsClosedWithBothCollidingPaths(): void {
        $user = $this->userManager->createUser(self::TEST_UID, 'collision-test-password'); // secrets-scan: allow (synthetic fixture)
        self::assertInstanceOf(IUser::class, $user);
        $this->config->setValueString(AppId::VALUE, ExposedHomeUsers::CONFIG_KEY, json_encode([self::TEST_UID], JSON_THROW_ON_ERROR));

        $home = $this->rootFolder->getUserFolder(self::TEST_UID);
        $home->newFolder('Documents');
        $home->newFolder('documents');

        $server = new SabreServer(new BackupRootCollection($this->config, $this->rootFolder, $this->userManager));
        $server->setBaseUri('/');
        $request = new SabreRequest('PROPFIND', '/files/' . self::TEST_UID . '/data/', ['Depth' => '1'], null);
        $request->setBaseUrl('/');
        $server->httpRequest = $request;

        $response = (new DavInvoker())->invoke($server);

        self::assertSame(403, $response->getStatus());
        $body = $response->getBody();
        self::assertIsString($body);
        self::assertStringContainsString('Case-insensitive name collision detected', $body);
        self::assertStringContainsString('files/' . self::TEST_UID . '/data/Documents/', $body);
        self::assertStringContainsString('files/' . self::TEST_UID . '/data/documents/', $body);
        self::assertStringContainsString('Resolve manually before backup', $body);
    }
}
