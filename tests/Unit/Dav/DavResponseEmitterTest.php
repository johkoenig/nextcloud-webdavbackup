<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\DavResponseEmitter;
use PHPUnit\Framework\TestCase;
use Sabre\HTTP\Response as SabreResponse;

/** Verifies streamed DAV response emission and header handling. */
final class DavResponseEmitterTest extends TestCase {
    /**
     * Response emitter under test.
     *
     * @var DavResponseEmitter
     */
    private DavResponseEmitter $emitter;

    /** Creates a fresh response emitter before each test. */
    protected function setUp(): void {
        $this->emitter = new DavResponseEmitter();
    }

    public function testHeaderLinesWithSingleValueHeaders(): void {
        $response = new SabreResponse(200);
        $response->setHeader('Content-Type', 'text/plain');
        $response->setHeader('X-Custom', 'value');

        $lines = $this->emitter->headerLines($response);

        self::assertContains('Content-Type: text/plain', $lines);
        self::assertContains('X-Custom: value', $lines);
    }

    public function testHeaderLinesWithMultiValueHeader(): void {
        $response = new SabreResponse(200);
        $response->setHeader('X-Multi', ['one', 'two']);

        $lines = $this->emitter->headerLines($response);

        self::assertContains('X-Multi: one', $lines);
        self::assertContains('X-Multi: two', $lines);
    }

    public function testHeaderLinesWithNoHeaders(): void {
        $response = new SabreResponse(204);

        self::assertSame([], $this->emitter->headerLines($response));
    }

    public function testEmitSetsStatusCode(): void {
        $response = new SabreResponse(207);
        $response->setBody('body');

        ob_start();
        $this->emitter->emit($response);
        ob_end_clean();

        self::assertSame(207, http_response_code());
    }

    public function testEmitOutputsStringBody(): void {
        $response = new SabreResponse(200);
        $response->setBody('hello world');

        ob_start();
        $this->emitter->emit($response);
        $output = ob_get_clean();

        self::assertSame('hello world', $output);
    }

    public function testEmitOutputsStreamBody(): void {
        $stream = fopen('php://memory', 'r+');
        self::assertIsResource($stream);
        fwrite($stream, 'streamed content');
        rewind($stream);

        $response = new SabreResponse(200);
        $response->setBody($stream);

        ob_start();
        $this->emitter->emit($response);
        $output = ob_get_clean();

        self::assertSame('streamed content', $output);
        fclose($stream);
    }

    public function testEmitLimitsStreamToContentLength(): void {
        $stream = fopen('php://memory', 'r+');
        self::assertIsResource($stream);
        fwrite($stream, 'hello world');
        rewind($stream);

        $response = new SabreResponse(206);
        $response->setHeader('Content-Length', '5');
        $response->setHeader('Content-Range', 'bytes 0-4/11');
        $response->setBody($stream);

        ob_start();
        $this->emitter->emit($response);
        $output = ob_get_clean();

        self::assertSame('hello', $output);
        fclose($stream);
    }

    public function testEmitDoesNotOutputStreamWhenContentLengthIsZero(): void {
        $stream = fopen('php://memory', 'r+');
        self::assertIsResource($stream);
        fwrite($stream, 'hidden');
        rewind($stream);

        $response = new SabreResponse(200);
        $response->setHeader('Content-Length', '0');
        $response->setBody($stream);

        ob_start();
        $this->emitter->emit($response);
        $output = ob_get_clean();

        self::assertSame('', $output);
        fclose($stream);
    }

    public function testEmitStopsAtEndOfStreamBeforeContentLength(): void {
        $stream = fopen('php://memory', 'r+');
        self::assertIsResource($stream);
        fwrite($stream, 'short');
        rewind($stream);

        $response = new SabreResponse(200);
        $response->setHeader('Content-Length', '100');
        $response->setBody($stream);

        ob_start();
        $this->emitter->emit($response);
        $output = ob_get_clean();

        self::assertSame('short', $output);
        fclose($stream);
    }

    public function testEmitLimitsStringBodyToContentLength(): void {
        $response = new SabreResponse(200);
        $response->setHeader('Content-Length', '5');
        $response->setBody('hello world');

        ob_start();
        $this->emitter->emit($response);
        $output = ob_get_clean();

        self::assertSame('hello', $output);
    }

    public function testEmitWithEmptyBody(): void {
        $response = new SabreResponse(204);

        ob_start();
        $this->emitter->emit($response);
        $output = ob_get_clean();

        self::assertSame('', $output);
        self::assertSame(204, http_response_code());
    }
}
