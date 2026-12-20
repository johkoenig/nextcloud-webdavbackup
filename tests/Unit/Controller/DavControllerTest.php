<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Tests\Unit\Controller;

use OCA\WebdavBackup\Auth\BasicAuthParser;
use OCA\WebdavBackup\Auth\BackupAccountAuth;
use OCA\WebdavBackup\Controller\DavController;
use OCA\WebdavBackup\Dav\BackupRootCollection;
use OCA\WebdavBackup\Dav\DavInvoker;
use OCA\WebdavBackup\Dav\DavResponse;
use OCA\WebdavBackup\Dav\DavServerFactory;
use OCP\Files\File;
use OCP\Files\Folder;
use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IRequest;
use OCP\IUser;
use OCP\IUserManager;
use OCP\IUserSession;
use OCP\Security\IHasher;
use PHPUnit\Framework\TestCase;

final class DavControllerTest extends TestCase {
    private array $serverBackup;

    protected function setUp(): void {
        $this->serverBackup = $_SERVER;
        $_SERVER['REQUEST_METHOD'] = 'GET';
        $_SERVER['REQUEST_URI'] = '/';
        unset($_SERVER['PHP_AUTH_USER'], $_SERVER['PHP_AUTH_PW']);

        // OCP\AppFramework\Http\Response::getHeaders() resolves the current
        // request and user session through the server container; provide a
        // synthetic one.
        $request = $this->createStub(IRequest::class);
        $request->method('getId')->willReturn('test-request-id');
        $userSession = $this->createStub(IUserSession::class);
        $userSession->method('getUser')->willReturn(null);
        \OC::$server = new class ($request, $userSession) {
            public function __construct(
                private readonly IRequest $request,
                private readonly IUserSession $userSession,
            ) {
            }

            public function get(string $service): mixed {
                return match ($service) {
                    IRequest::class => $this->request,
                    IUserSession::class => $this->userSession,
                    default => throw new \RuntimeException('Unexpected service requested: ' . $service),
                };
            }
        };
    }

    protected function tearDown(): void {
        $_SERVER = $this->serverBackup;
        \OC::$server = null;
    }

    private function makeController(string $authorizationHeader, string $method = 'PROPFIND'): DavController {
        $request = $this->createStub(IRequest::class);
        $request->method('getHeader')->willReturnCallback(
            static fn (string $name): string => match ($name) {
                'Authorization' => $authorizationHeader,
                'Depth' => '1',
                default => '',
            },
        );
        $request->method('getMethod')->willReturn($method);
        $request->method('getScriptName')->willReturn('/index.php');

        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueString')->willReturnMap([
            ['webdavbackup', 'basic_auth_handle', '', false, 'backup-handle'],
            ['webdavbackup', 'basic_auth_password_hash', '', false, '$2y$somehash'],
            ['webdavbackup', 'exposed_home_users', '', false, '["alice"]'],
        ]);

        $hasher = $this->createStub(IHasher::class);
        $hasher->method('verify')->willReturnCallback(
            static fn (string $message, string $hash): bool => $message === 's3cret',
        );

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

        return new DavController(
            'webdavbackup',
            $request,
            new BasicAuthParser(),
            new BackupAccountAuth($config, $hasher),
            new DavServerFactory(new BackupRootCollection($config, $rootFolder, $userManager)),
            new DavInvoker(),
        );
    }

    public function testMissingCredentialsAreUnauthorized(): void {
        $response = $this->makeController('')->handle('');
        self::assertSame(401, $response->getStatus());
        self::assertArrayHasKey('WWW-Authenticate', $response->getHeaders());
    }

    public function testWrongPasswordIsUnauthorized(): void {
        $response = $this->makeController('Basic ' . base64_encode('backup-handle:wrong'))->handle('');
        self::assertSame(401, $response->getStatus());
    }

    public function testUnknownHandleIsUnauthorized(): void {
        $response = $this->makeController('Basic ' . base64_encode('other-handle:s3cret'))->handle('');
        self::assertSame(401, $response->getStatus());
    }

    public function testValidCredentialsServePropfind(): void {
        $response = $this->makeController('Basic ' . base64_encode('backup-handle:s3cret'))->handle('');
        self::assertInstanceOf(DavResponse::class, $response);
        self::assertSame(207, $response->getStatus());
        self::assertStringContainsString('alice', $response->render());
    }

    public function testValidCredentialsServeGet(): void {
        $response = $this->makeController('Basic ' . base64_encode('backup-handle:s3cret'), 'GET')->handle('alice/hello.txt');
        self::assertInstanceOf(DavResponse::class, $response);
        self::assertSame(200, $response->getStatus());
        self::assertSame('hello world', $response->render());
    }

    public function testWriteMethodIsAnsweredWith403(): void {
        $response = $this->makeController('Basic ' . base64_encode('backup-handle:s3cret'), 'DELETE')->handle('alice/hello.txt');
        self::assertSame(403, $response->getStatus());
    }

    public function testPhpAuthServerVariableFallback(): void {
        $_SERVER['PHP_AUTH_USER'] = 'backup-handle';
        $_SERVER['PHP_AUTH_PW'] = 's3cret';
        $response = $this->makeController('')->handle('');
        self::assertInstanceOf(DavResponse::class, $response);
        self::assertSame(207, $response->getStatus());
    }
}
