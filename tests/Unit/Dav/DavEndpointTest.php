<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Account\BackupAccountList;
use OCA\WebdavBackup\Auth\BasicAuthParser;
use OCA\WebdavBackup\Auth\BackupAccountAuth;
use OCA\WebdavBackup\Dav\BackupRootCollection;
use OCA\WebdavBackup\Dav\DavEndpoint;
use OCA\WebdavBackup\Dav\DavInvoker;
use OCA\WebdavBackup\Dav\DavServerFactory;
use OCP\Files\File;
use OCP\Files\Folder;
use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IUser;
use OCP\IUserManager;
use OCP\Security\IHasher;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

/** Verifies the complete HTTP DAV endpoint contract with synthetic fixtures. */
final class DavEndpointTest extends TestCase {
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
     * Builds an endpoint with synthetic authentication and encryption states.
     *
     * @param bool $encrypted Whether the synthetic file is encrypted
     * @param bool $encryptionEnabled Whether server encryption is enabled
     * @param bool $masterKeyEnabled Whether master-key encryption is enabled
     * @return DavEndpoint Endpoint wired to deterministic DAV fixtures
     */
    private function makeEndpoint(bool $encrypted = false, bool $encryptionEnabled = false, bool $masterKeyEnabled = false): DavEndpoint {
        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueString')->willReturnMap([
            ['webdavbackup', BackupAccountList::CONFIG_KEY_ACCOUNTS, '', true, json_encode([['handle' => 'bv-handle', 'passwordHash' => '$2y$somehash']], JSON_THROW_ON_ERROR)],
            ['webdavbackup', 'exposed_home_users', '', false, '["alice"]'],
        ]);
        $config->method('getValueBool')->willReturnCallback(
            static fn (string $app, string $key, bool $default = false): bool => match (true) {
                $app === 'core' && $key === 'encryption_enabled' => $encryptionEnabled,
                $app === 'encryption' && $key === 'useMasterKey' => $masterKeyEnabled,
                default => $default,
            },
        );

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
        $hello->method('getId')->willReturn(12345);
        $hello->method('getSize')->willReturn(11);
        $hello->method('getEtag')->willReturn('etag1');
        $hello->method('getMTime')->willReturn(1700000000);
        $hello->method('getMimeType')->willReturn('text/plain');
        $hello->method('isEncrypted')->willReturn($encrypted);
        $hello->method('fopen')->willReturn($stream);

        $aliceFolder = $this->createStub(Folder::class);
        $aliceFolder->method('getDirectoryListing')->willReturn([$hello]);
        $aliceFolder->method('getSize')->willReturn(11);
        $aliceFolder->method('getMTime')->willReturn(1700000000);

        $rootFolder = $this->createStub(IRootFolder::class);
        $rootFolder->method('getUserFolder')->willReturn($aliceFolder);

        $user = $this->createStub(IUser::class);
        $user->method('isEnabled')->willReturn(true);
        $userManager = $this->createStub(IUserManager::class);
        $userManager->method('get')->willReturn($user);

        return new DavEndpoint(
            new BasicAuthParser(),
            new BackupAccountAuth(new BackupAccountList($config), $hasher),
            new DavServerFactory(new BackupRootCollection($config, $rootFolder, $userManager)),
            new DavInvoker(),
        );
    }

    /**
     * Requests and decodes a manifest through the complete endpoint.
     *
     * @param string $path Raw request path passed to the endpoint
     * @param bool $encrypted Whether the synthetic file is encrypted
     * @param bool $encryptionEnabled Whether server encryption is enabled
     * @param bool $masterKeyEnabled Whether master-key encryption is enabled
     * @return array<string, mixed> Decoded JSON manifest payload
     */
    private function getManifest(
        string $path,
        bool $encrypted = false,
        bool $encryptionEnabled = false,
        bool $masterKeyEnabled = false,
    ): array {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint($encrypted, $encryptionEnabled, $masterKeyEnabled)
            ->handle($header, 'GET', $path, [], null, self::BASE_URI);
        self::assertSame(200, $response->getStatus());
        $headers = $response->getHeaders();
        self::assertSame(['application/json'], $headers['Content-Type'] ?? null);
        $body = $response->getBody();
        if (is_resource($body)) {
            $body = stream_get_contents($body);
        }
        self::assertIsString($body);
        $payload = json_decode($body, true, 512, JSON_THROW_ON_ERROR);
        self::assertIsArray($payload);
        return $payload;
    }

    public function testMissingCredentialsAreUnauthorized(): void {
        $response = $this->makeEndpoint()->handle('', 'PROPFIND', '/', ['Depth' => '1'], null, self::BASE_URI);
        self::assertSame(401, $response->getStatus());
        $headers = $response->getHeaders();
        self::assertArrayHasKey('WWW-Authenticate', $headers);
    }

    public function testWrongPasswordIsUnauthorized(): void {
        $header = 'Basic ' . base64_encode('bv-handle:wrong');
        $response = $this->makeEndpoint()->handle($header, 'PROPFIND', '/', ['Depth' => '1'], null, self::BASE_URI);
        self::assertSame(401, $response->getStatus());
    }

    public function testUnknownHandleIsUnauthorized(): void {
        $header = 'Basic ' . base64_encode('other-handle:s3cret');
        $response = $this->makeEndpoint()->handle($header, 'PROPFIND', '/', ['Depth' => '1'], null, self::BASE_URI);
        self::assertSame(401, $response->getStatus());
    }

    public function testMalformedHeaderIsUnauthorized(): void {
        $response = $this->makeEndpoint()->handle('Bearer some-token', 'PROPFIND', '/', ['Depth' => '1'], null, self::BASE_URI);
        self::assertSame(401, $response->getStatus());
    }

    public function testValidCredentialsServePropfind(): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint()->handle($header, 'PROPFIND', '/', ['Depth' => '1'], null, self::BASE_URI);
        self::assertSame(207, $response->getStatus());
        $body = $response->getBody();
        self::assertIsString($body);
        self::assertSame(3, substr_count($body, '<d:response>'));
        self::assertStringContainsString('/remote.php/webdavbackup/dav/files/', $body);
        self::assertStringContainsString('/remote.php/webdavbackup/dav/manifest.json', $body);
        self::assertStringNotContainsString('/remote.php/webdavbackup/dav/alice/', $body);
    }

    public function testFilesAppPropfindListsConfiguredUsers(): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint()->handle($header, 'PROPFIND', '/files/', ['Depth' => '1'], null, self::BASE_URI);
        self::assertSame(207, $response->getStatus());
        $body = $response->getBody();
        self::assertIsString($body);
        self::assertSame(3, substr_count($body, '<d:response>'));
        self::assertStringContainsString('/remote.php/webdavbackup/dav/files/alice/', $body);
        self::assertStringContainsString('/remote.php/webdavbackup/dav/files/manifest.json', $body);
    }

    public function testUserHomePropfindContainsDataAndManifest(): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint()->handle($header, 'PROPFIND', '/files/alice/', ['Depth' => '1'], null, self::BASE_URI);
        self::assertSame(207, $response->getStatus());
        $body = $response->getBody();
        self::assertIsString($body);
        self::assertSame(3, substr_count($body, '<d:response>'));
        self::assertStringContainsString('/remote.php/webdavbackup/dav/files/alice/data/', $body);
        self::assertStringContainsString('/remote.php/webdavbackup/dav/files/alice/manifest.json', $body);
        self::assertStringNotContainsString('hello.txt', $body);
    }

    public function testOldUserPathReturns404(): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint()->handle($header, 'GET', '/alice/hello.txt', [], null, self::BASE_URI);
        self::assertSame(404, $response->getStatus());
        $body = $response->getBody();
        self::assertIsString($body);
        self::assertStringNotContainsString('hello world', $body);
    }

    public function testValidCredentialsServeGet(): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint()->handle($header, 'GET', '/files/alice/data/hello.txt', [], null, self::BASE_URI);
        self::assertSame(200, $response->getStatus());
        $body = $response->getBody();
        if (is_resource($body)) {
            $body = stream_get_contents($body);
        }
        self::assertSame('hello world', $body);
    }

    public function testGlobalManifestGet(): void {
        $payload = $this->getManifest('/manifest.json');
        self::assertSame(['version', 'generated', 'apps', 'appCount'], array_keys($payload));
        self::assertSame(2, $payload['version']);
        self::assertSame(['files'], $payload['apps']);
        self::assertSame(1, $payload['appCount']);
        self::assertIsString($payload['generated']);
        self::assertNotSame('', $payload['generated']);
    }

    public function testAppManifestGet(): void {
        $payload = $this->getManifest('/files/manifest.json');
        self::assertSame(['version', 'generated', 'app', 'users', 'totalBytes'], array_keys($payload));
        self::assertSame(2, $payload['version']);
        self::assertSame('files', $payload['app']);
        self::assertSame(['alice'], $payload['users']);
        self::assertSame(11, $payload['totalBytes']);
    }

    public function testUserManifestGet(): void {
        $payload = $this->getManifest('/files/alice/manifest.json');
        self::assertSame(['version', 'generated', 'user', 'totalBytes', 'lastModified'], array_keys($payload));
        self::assertSame(2, $payload['version']);
        self::assertSame('alice', $payload['user']);
        self::assertSame(11, $payload['totalBytes']);
        self::assertSame(1700000000, $payload['lastModified']);
    }

    public function testPerUserEncryptedAppAndUserManifestsFailClosed(): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $endpoint = $this->makeEndpoint(true, true, false);
        foreach (['/files/manifest.json', '/files/alice/manifest.json'] as $path) {
            $response = $endpoint->handle($header, 'GET', $path, [], null, self::BASE_URI);
            self::assertSame(403, $response->getStatus());
            $headers = $response->getHeaders();
            self::assertSame(['unsupported-encryption'], $headers['X-WebDAV-Backup-Status'] ?? null);
        }
        $payload = $this->getManifest('/manifest.json', true, true, false);
        self::assertSame(['files'], $payload['apps']);
    }

    public function testOptionsAdvertisesOnlyReadMethods(): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint()->handle($header, 'OPTIONS', '/', [], null, self::BASE_URI);
        self::assertSame(200, $response->getStatus());
        $headers = $response->getHeaders();
        self::assertSame(['OPTIONS, GET, HEAD, PROPFIND'], $headers['Allow'] ?? null);
        self::assertSame(['1'], $headers['DAV'] ?? null);
        self::assertSame(['DAV'], $headers['MS-Author-Via'] ?? null);
        self::assertSame(['bytes'], $headers['Accept-Ranges'] ?? null);
        self::assertSame(['0'], $headers['Content-Length'] ?? null);
    }

    public function testOptionsStillRequiresAuthentication(): void {
        $response = $this->makeEndpoint()->handle('', 'OPTIONS', '/', [], null, self::BASE_URI);
        self::assertSame(401, $response->getStatus());
    }

    public function testHeadReturnsMetadataWithoutBody(): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint()->handle($header, 'HEAD', '/files/alice/data/hello.txt', [], null, self::BASE_URI);
        self::assertSame(200, $response->getStatus());
        $headers = $response->getHeaders();
        self::assertSame([11], $headers['Content-Length'] ?? null);
        $body = $response->getBody();
        self::assertTrue($body === null || $body === '');
    }

    public function testRangeGetReturnsPartialContentHeaders(): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint()->handle($header, 'GET', '/files/alice/data/hello.txt', ['Range' => 'bytes=0-4'], null, self::BASE_URI);
        self::assertSame(206, $response->getStatus());
        $headers = $response->getHeaders();
        self::assertSame(['bytes 0-4/11'], $headers['Content-Range'] ?? null);
        self::assertSame([5], $headers['Content-Length'] ?? null);
    }

    public function testInvalidRangeIsRejected(): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint()->handle($header, 'GET', '/files/alice/data/hello.txt', ['Range' => 'bytes=99-100'], null, self::BASE_URI);
        self::assertSame(416, $response->getStatus());
    }

    /**
     * Provides raw traversal paths that must never serve file content.
     *
     * @return array<string, array{string}> Named path fixtures
     */
    public static function traversalPaths(): array {
        return [
            'decoded dots' => ['/../outside.txt'],
            'decoded existing target' => ['/files/alice/data/documents/../../../../files/alice/data/hello.txt'],
            'encoded dots' => ['/%2e%2e/outside.txt'],
            'uppercase encoded dots' => ['/%2E%2E/outside.txt'],
            'encoded slashes' => ['/files%2falice%2f..%2f..%2foutside.txt'],
            'double encoded dots' => ['/files/alice/%252e%252e/outside.txt'],
            'encoded backslash' => ['/files/alice/..%5coutside.txt'],
            'existing target' => ['/files/alice/data/documents/%2e%2e/%2e%2e/%2e%2e/%2e%2e/files/alice/data/hello.txt'],
        ];
    }

    #[DataProvider('traversalPaths')]
    public function testTraversalDoesNotServeFiles(string $path): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint()->handle($header, 'GET', $path, [], null, self::BASE_URI);
        self::assertSame(404, $response->getStatus());
        $body = $response->getBody();
        if (is_resource($body)) {
            $body = stream_get_contents($body);
        }
        self::assertStringNotContainsString('hello world', (string)$body);
    }

    /**
     * Provides write methods that the read-only endpoint must reject.
     *
     * @return array<string, array{string}> Named HTTP method fixtures
     */
    public static function writeMethods(): array {
        return [
            'PUT' => ['PUT'],
            'DELETE' => ['DELETE'],
            'MKCOL' => ['MKCOL'],
            'PROPPATCH' => ['PROPPATCH'],
            'COPY' => ['COPY'],
            'MOVE' => ['MOVE'],
            'LOCK' => ['LOCK'],
            'UNLOCK' => ['UNLOCK'],
        ];
    }

    public function testMasterKeyEncryptedGetRemainsReadable(): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint(true, true, true)->handle($header, 'GET', '/files/alice/data/hello.txt', [], null, self::BASE_URI);
        self::assertSame(200, $response->getStatus());
    }

    public function testPerUserEncryptedGetReturns403WithStatusHeader(): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint(true, true, false)->handle($header, 'GET', '/files/alice/data/hello.txt', [], null, self::BASE_URI);
        self::assertSame(403, $response->getStatus());
        $headers = $response->getHeaders();
        self::assertSame(['unsupported-encryption'], $headers['X-WebDAV-Backup-Status'] ?? null);
        $body = $response->getBody();
        self::assertIsString($body);
        self::assertStringContainsString('Encrypted content is not supported in the current key mode', $body);
    }

    #[DataProvider('writeMethods')]
    public function testWriteMethodsAreAnsweredWith403(string $method): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint()->handle($header, $method, '/files/alice/data/hello.txt', [], null, self::BASE_URI);
        self::assertSame(403, $response->getStatus());
    }

    public function testWriteMethodsAreAnsweredWith403OnManifests(): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $endpoint = $this->makeEndpoint();
        foreach (['/manifest.json', '/files/manifest.json', '/files/alice/manifest.json'] as $path) {
            foreach (array_keys(self::writeMethods()) as $method) {
                $response = $endpoint->handle($header, $method, $path, [], null, self::BASE_URI);
                self::assertSame(403, $response->getStatus());
            }
        }
    }

    #[DataProvider('writeMethods')]
    public function testWriteMethodsStillRequireAuthentication(string $method): void {
        $response = $this->makeEndpoint()->handle('', $method, '/files/alice/data/hello.txt', [], null, self::BASE_URI);
        self::assertSame(401, $response->getStatus());
    }

    public function testUnauthorizedResponseCarriesWwwAuthenticateHeader(): void {
        $response = $this->makeEndpoint()->handle('', 'GET', '/', [], null, self::BASE_URI);
        self::assertSame(401, $response->getStatus());
        $headers = $response->getHeaders();
        self::assertArrayHasKey('WWW-Authenticate', $headers);
        $value = $headers['WWW-Authenticate'];
        $values = is_array($value) ? $value : [$value];
        self::assertNotEmpty($values);
        self::assertStringContainsString('Basic', (string)$values[0]);
        self::assertStringContainsString('webdavbackup', (string)$values[0]);
    }

    /**
     * Provides unsupported methods that must receive a DAV error response.
     *
     * @return array<string, array{string}> Named HTTP method fixtures
     */
    public static function unknownMethods(): array {
        return [
            'ACL' => ['ACL'],
            'SEARCH' => ['SEARCH'],
            'BIND' => ['BIND'],
            'UNBIND' => ['UNBIND'],
            'REBIND' => ['REBIND'],
            'CHECKOUT' => ['CHECKOUT'],
            'CHECKIN' => ['CHECKIN'],
            'UPDATE' => ['UPDATE'],
            'LABEL' => ['LABEL'],
            'REPORT' => ['REPORT'],
            'MKWORKSPACE' => ['MKWORKSPACE'],
            'SUBSCRIBE' => ['SUBSCRIBE'],
            'UNSUBSCRIBE' => ['UNSUBSCRIBE'],
            'NOTIFY' => ['NOTIFY'],
            'POLL' => ['POLL'],
            'ORDERPATCH' => ['ORDERPATCH'],
        ];
    }

    #[DataProvider('unknownMethods')]
    public function testUnknownMethodsAreAnsweredWith403(string $method): void {
        $header = 'Basic ' . base64_encode('bv-handle:s3cret');
        $response = $this->makeEndpoint()->handle($header, $method, '/files/alice/data/hello.txt', [], null, self::BASE_URI);
        self::assertSame(403, $response->getStatus());
    }

    #[DataProvider('unknownMethods')]
    public function testUnknownMethodsStillRequireAuthentication(string $method): void {
        $response = $this->makeEndpoint()->handle('', $method, '/files/alice/data/hello.txt', [], null, self::BASE_URI);
        self::assertSame(401, $response->getStatus());
    }
}
