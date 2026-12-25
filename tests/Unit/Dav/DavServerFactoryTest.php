<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\BackupRootCollection;
use OCA\WebdavBackup\Dav\DavInvoker;
use OCA\WebdavBackup\Dav\DavServerFactory;
use OCP\Files\File;
use OCP\Files\Folder;
use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IUser;
use OCP\IUserManager;
use PHPUnit\Framework\TestCase;
use Sabre\DAV\Server as SabreServer;
use Sabre\HTTP\Response as SabreResponse;

/** Verifies Sabre server construction and request execution. */
final class DavServerFactoryTest extends TestCase {
    /**
     * DAV base URI used by synthetic requests.
     *
     * @var string
     */
    private const BASE_URI = '/remote.php/webdavbackup/dav/';

    /**
     * Original server superglobal preserved for test isolation.
     *
     * @var array<string, mixed>
     */
    private array $serverBackup;

    /** Sets deterministic request server variables before each test. */
    protected function setUp(): void {
        $this->serverBackup = $_SERVER;
        $_SERVER['REQUEST_METHOD'] = 'GET';
        $_SERVER['REQUEST_URI'] = '/';
    }

    /** Restores the original server superglobal after each test. */
    protected function tearDown(): void {
        $_SERVER = $this->serverBackup;
    }

    /**
     * Builds a factory backed by one synthetic user and file.
     *
     * @return DavServerFactory Factory with deterministic DAV fixtures
     */
    private function makeFactory(): DavServerFactory {
        $stream = fopen('php://memory', 'r+');
        self::assertIsResource($stream);
        fwrite($stream, 'hello world');
        rewind($stream);

        $hello = $this->createStub(File::class);
        $hello->method('getName')->willReturn('hello.txt');
        $hello->method('getSize')->willReturn(11);
        $hello->method('getEtag')->willReturn('etag1');
        $hello->method('getMTime')->willReturn(1700000000);
        $hello->method('getMimeType')->willReturn('text/plain');
        $hello->method('fopen')->willReturn($stream);

        $aliceFolder = $this->createStub(Folder::class);
        $aliceFolder->method('getDirectoryListing')->willReturn([$hello]);
        $aliceFolder->method('getMTime')->willReturn(1700000000);

        $rootFolder = $this->createStub(IRootFolder::class);
        $rootFolder->method('getUserFolder')->willReturn($aliceFolder);

        $user = $this->createStub(IUser::class);
        $user->method('isEnabled')->willReturn(true);
        $userManager = $this->createStub(IUserManager::class);
        $userManager->method('get')->willReturn($user);

        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueString')->willReturnMap([
            ['webdavbackup', 'exposed_home_users', '', false, '["alice"]'],
        ]);

        return new DavServerFactory(new BackupRootCollection($config, $rootFolder, $userManager));
    }

    public function testCreatesServerWithExplicitRequest(): void {
        $server = $this->makeFactory()->create('PROPFIND', 'files/alice/data/hello.txt', ['Depth' => '0'], null, self::BASE_URI);
        self::assertInstanceOf(SabreServer::class, $server);
        self::assertSame('PROPFIND', $server->httpRequest->getMethod());
        self::assertSame('files/alice/data/hello.txt', $server->httpRequest->getPath());
        self::assertSame(self::BASE_URI, $server->getBaseUri());
    }

    public function testPropfindListsFilesApp(): void {
        $server = $this->makeFactory()->create('PROPFIND', '', ['Depth' => '1'], null, self::BASE_URI);
        $response = (new DavInvoker())->invoke($server);
        self::assertSame(207, $response->getStatus());
        $body = $response->getBody();
        self::assertIsString($body);
        self::assertSame(3, substr_count($body, '<d:response>'));
        self::assertStringContainsString('files', $body);
        self::assertStringContainsString('manifest.json', $body);
        self::assertStringNotContainsString('alice', $body);
    }

    public function testGetDeliversFileContent(): void {
        $server = $this->makeFactory()->create('GET', 'files/alice/data/hello.txt', [], null, self::BASE_URI);
        $response = (new DavInvoker())->invoke($server);
        self::assertSame(200, $response->getStatus());
        $body = $response->getBody();
        if (is_resource($body)) {
            $body = stream_get_contents($body);
        }
        self::assertSame('hello world', $body);
    }

    public function testPutIsAnsweredWith403(): void {
        $server = $this->makeFactory()->create('PUT', 'files/alice/data/new.txt', [], 'data', self::BASE_URI);
        $response = (new DavInvoker())->invoke($server);
        self::assertSame(403, $response->getStatus());
    }

    public function testDeleteIsAnsweredWith403(): void {
        $server = $this->makeFactory()->create('DELETE', 'files/alice/data/hello.txt', [], null, self::BASE_URI);
        $response = (new DavInvoker())->invoke($server);
        self::assertSame(403, $response->getStatus());
    }
}
