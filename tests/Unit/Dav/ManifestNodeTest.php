<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\ManifestNode;
use PHPUnit\Framework\TestCase;
use Sabre\DAV\Exception\Forbidden;

/** Verifies manifest-node metadata, content generation, and errors. */
final class ManifestNodeTest extends TestCase {
    public function testReadPropertiesAndPayloadAreConsistent(): void {
        $calls = 0;
        $payload = "{\"version\":1}\n";
        $node = new ManifestNode(function () use (&$calls, $payload): string {
            $calls++;
            return $payload;
        }, 1700000000);

        self::assertSame('manifest.json', $node->getName());
        self::assertSame('application/json', $node->getContentType());
        self::assertSame(1700000000, $node->getLastModified());
        self::assertSame(strlen($payload), $node->getSize());
        self::assertSame(hash('sha256', $payload), $node->getETag());
        $stream = $node->get();
        self::assertIsResource($stream);
        self::assertSame($payload, stream_get_contents($stream));
        fclose($stream);
        self::assertSame(strlen($payload), $node->getSize());
        self::assertSame(1, $calls);
    }

    public function testEmptyPayload(): void {
        $node = new ManifestNode(static fn (): string => '', 1700000000);
        self::assertSame(0, $node->getSize());
        $stream = $node->get();
        self::assertIsResource($stream);
        self::assertSame('', stream_get_contents($stream));
        fclose($stream);
    }

    public function testLargePayloadIsStreamed(): void {
        $payload = str_repeat('a', 2 * 1048576 + 123);
        $node = new ManifestNode(static fn (): string => $payload, 1700000000);
        $stream = $node->get();
        self::assertIsResource($stream);
        $context = hash_init('sha256');
        self::assertSame(strlen($payload), hash_update_stream($context, $stream));
        fclose($stream);
        self::assertSame(hash('sha256', $payload), hash_final($context));
    }

    public function testFactoryExceptionPropagates(): void {
        $node = new ManifestNode(static function (): string {
            throw new Forbidden('Manifest failed');
        }, 1700000000);
        $this->expectException(Forbidden::class);
        $this->expectExceptionMessage('Manifest failed');
        $node->getSize();
    }

    public function testPutIsForbidden(): void {
        $this->expectException(Forbidden::class);
        $this->makeNode()->put('data');
    }

    public function testDeleteIsForbidden(): void {
        $this->expectException(Forbidden::class);
        $this->makeNode()->delete();
    }

    public function testSetNameIsForbidden(): void {
        $this->expectException(Forbidden::class);
        $this->makeNode()->setName('renamed.json');
    }

    /**
     * Builds a manifest node with an empty JSON payload.
     *
     * @return ManifestNode Node used by write-refusal tests
     */
    private function makeNode(): ManifestNode {
        return new ManifestNode(static fn (): string => "{}\n", 1700000000);
    }
}
