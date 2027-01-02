<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\CaseInsensitiveNameCollision;
use OCA\WebdavBackup\Dav\DavInvoker;
use OCA\WebdavBackup\Dav\FileContentUnavailable;
use OCA\WebdavBackup\Dav\UnsupportedEncryptedContent;
use PHPUnit\Framework\TestCase;
use Sabre\DAV\Exception\Forbidden;
use Sabre\DAV\Exception\NotFound;
use Sabre\DAV\Server as SabreServer;
use Sabre\HTTP\Request as SabreRequest;

/** Verifies DAV invocation and exception-to-response translation. */
final class DavInvokerTest extends TestCase {
    /**
     * Builds a Sabre server stub that throws the supplied exception.
     *
     * @param \Throwable $e Exception raised by the stubbed DAV method
     * @return SabreServer Server stub configured to throw
     */
    private function makeServerThrowing(\Throwable $e): SabreServer {
        $server = $this->createStub(SabreServer::class);
        $server->httpRequest = new SabreRequest('GET', '/', [], null);
        $server->method('invokeMethod')->willThrowException($e);
        return $server;
    }

    public function testUnsupportedEncryptedContentMessageIsPreserved(): void {
        $invoker = new DavInvoker();
        $server = $this->makeServerThrowing(new UnsupportedEncryptedContent());

        $response = $invoker->invoke($server);

        self::assertSame(403, $response->getStatus());
        $body = $response->getBody();
        self::assertIsString($body);
        self::assertStringContainsString('Encrypted content is not supported in the current key mode', $body);
        $headers = $response->getHeaders();
        self::assertSame(['unsupported-encryption'], $headers['X-WebDAV-Backup-Status'] ?? null);
    }

    public function testCaseInsensitiveNameCollisionMessageIsPreserved(): void {
        $invoker = new DavInvoker();
        $server = $this->makeServerThrowing(new CaseInsensitiveNameCollision(
            'files/testuser1/data/Documents/',
            'files/testuser1/data/documents/',
        ));

        $response = $invoker->invoke($server);

        self::assertSame(403, $response->getStatus());
        $body = $response->getBody();
        self::assertIsString($body);
        self::assertStringContainsString('Case-insensitive name collision detected', $body);
        self::assertStringContainsString('files/testuser1/data/Documents/', $body);
        self::assertStringContainsString('files/testuser1/data/documents/', $body);
    }

    public function testForbiddenMessageIsSanitized(): void {
        $invoker = new DavInvoker();
        $server = $this->makeServerThrowing(new Forbidden('Sensitive internal path: /var/www/html/data/secret'));

        $response = $invoker->invoke($server);

        self::assertSame(403, $response->getStatus());
        $body = $response->getBody();
        self::assertIsString($body);
        self::assertStringNotContainsString('Sensitive internal path', $body);
        self::assertStringNotContainsString('/var/www/html', $body);
        self::assertStringContainsString('Forbidden', $body);
    }

    public function testNotFoundMessageIsSanitized(): void {
        $invoker = new DavInvoker();
        $server = $this->makeServerThrowing(new NotFound('File not found at /internal/path/secret.txt'));

        $response = $invoker->invoke($server);

        self::assertSame(404, $response->getStatus());
        $body = $response->getBody();
        self::assertIsString($body);
        self::assertStringNotContainsString('/internal/path', $body);
        self::assertStringNotContainsString('secret.txt', $body);
        self::assertStringContainsString('Not found', $body);
    }

    public function testNonDavExceptionReturnsSanitizedHttp500(): void {
        $invoker = new DavInvoker();
        $server = $this->makeServerThrowing(new \RuntimeException('Sensitive internal path: /var/www/html/data/secret'));

        $response = $invoker->invoke($server);

        self::assertSame(500, $response->getStatus());
        $body = $response->getBody();
        self::assertIsString($body);
        self::assertStringContainsString('Internal server error', $body);
        self::assertStringNotContainsString('Sensitive internal path', $body);
        self::assertStringNotContainsString('/var/www/html', $body);
        self::assertStringNotContainsString('RuntimeException', $body);
        self::assertSame(['application/xml; charset=utf-8'], $response->getHeaders()['Content-Type'] ?? null);
    }

    public function testFileStreamFailureReturnsSanitizedHttp500(): void {
        $invoker = new DavInvoker();
        $server = $this->makeServerThrowing(new FileContentUnavailable());

        $response = $invoker->invoke($server);

        self::assertSame(500, $response->getStatus());
        $body = $response->getBody();
        self::assertIsString($body);
        self::assertStringContainsString('Internal server error', $body);
        self::assertStringNotContainsString('Could not open file content', $body);
    }
}
