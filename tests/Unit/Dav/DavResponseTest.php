<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\DavResponse;
use OCP\IRequest;
use OCP\IUserSession;
use PHPUnit\Framework\TestCase;
use Sabre\HTTP\Response as SabreResponse;

final class DavResponseTest extends TestCase {
    protected function setUp(): void {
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
        \OC::$server = null;
    }
    public function testWrapsStatusHeadersAndStringBody(): void {
        $sabre = new SabreResponse();
        $sabre->setStatus(207);
        $sabre->setHeader('Content-Type', 'application/xml; charset=utf-8');
        $sabre->setBody('<multistatus/>');

        $response = new DavResponse($sabre);
        self::assertSame(207, $response->getStatus());
        self::assertSame('application/xml; charset=utf-8', $response->getHeaders()['Content-Type']);
        self::assertSame('<multistatus/>', $response->render());
    }

    public function testRenderReadsStreamBody(): void {
        $stream = fopen('php://memory', 'r+');
        self::assertIsResource($stream);
        fwrite($stream, 'stream-data');
        rewind($stream);

        $sabre = new SabreResponse();
        $sabre->setBody($stream);

        $response = new DavResponse($sabre);
        self::assertSame('stream-data', $response->render());
    }

    public function testRenderHandlesEmptyBody(): void {
        $response = new DavResponse(new SabreResponse());
        self::assertSame('', $response->render());
    }
}
