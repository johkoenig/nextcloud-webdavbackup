<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\HomeFileNode;
use OCP\Files\File;
use PHPUnit\Framework\TestCase;
use Sabre\DAV\Exception\Forbidden;

final class HomeFileNodeTest extends TestCase {
    private function makeNode(): HomeFileNode {
        $file = $this->createStub(File::class);
        $file->method('getName')->willReturn('notes.txt');
        $file->method('getSize')->willReturn(123);
        $file->method('getEtag')->willReturn('abc123');
        $file->method('getMTime')->willReturn(1700000000);
        $file->method('getMimeType')->willReturn('text/plain');
        $stream = fopen('php://memory', 'r');
        self::assertIsResource($stream);
        $file->method('fopen')->willReturn($stream);
        return new HomeFileNode($file);
    }

    public function testReadProperties(): void {
        $node = $this->makeNode();
        self::assertSame('notes.txt', $node->getName());
        self::assertSame(123, $node->getSize());
        self::assertSame('abc123', $node->getETag());
        self::assertSame('text/plain', $node->getContentType());
        self::assertSame(1700000000, $node->getLastModified());
    }

    public function testGetReturnsReadableStream(): void {
        $body = $this->makeNode()->get();
        self::assertIsResource($body);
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
        $this->makeNode()->setName('renamed.txt');
    }
}
