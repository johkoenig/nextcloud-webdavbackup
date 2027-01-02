<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\FileContentUnavailable;
use OCA\WebdavBackup\Dav\HomeFileNode;
use OCA\WebdavBackup\Dav\UnsupportedEncryptedContent;
use OCP\Files\File;
use OCP\IAppConfig;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use Sabre\DAV\Exception\Forbidden;

/** Verifies streamed home-file reads and write refusal. */
final class HomeFileNodeTest extends TestCase {
    /**
     * Builds a file node with configurable synthetic encryption states.
     *
     * @param bool $encrypted Whether the synthetic file is encrypted
     * @param bool $encryptionEnabled Whether server encryption is enabled
     * @param bool|null $masterKeyEnabled Optional master-key mode override
     * @return HomeFileNode File node backed by file and config stubs
     */
    private function makeNode(bool $encrypted = false, bool $encryptionEnabled = false, ?bool $masterKeyEnabled = null): HomeFileNode {
        $file = $this->createStub(File::class);
        $file->method('getName')->willReturn('notes.txt');
        $file->method('getSize')->willReturn(123);
        $file->method('getEtag')->willReturn('abc123');
        $file->method('getMTime')->willReturn(1700000000);
        $file->method('getMimeType')->willReturn('text/plain');
        $file->method('isEncrypted')->willReturn($encrypted);
        $stream = fopen('php://memory', 'r');
        self::assertIsResource($stream);
        $file->method('fopen')->willReturn($stream);

        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueBool')->willReturnCallback(
            static fn (string $app, string $key, bool $default = false): bool => match (true) {
                $app === 'core' && $key === 'encryption_enabled' => $encryptionEnabled,
                $app === 'encryption' && $key === 'useMasterKey' => $masterKeyEnabled ?? $default,
                default => $default,
            },
        );

        return new HomeFileNode($file, $config);
    }

    public function testReadProperties(): void {
        $node = $this->makeNode();
        self::assertSame('notes.txt', $node->getName());
        self::assertSame(123, $node->getSize());
        self::assertSame('abc123', $node->getETag());
        self::assertSame('text/plain', $node->getContentType());
        self::assertSame(1700000000, $node->getLastModified());
    }

    /**
     * Provides metadata methods that must enforce the encryption policy.
     *
     * @return array<string, array{string}> Metadata method names
     */
    public static function metadataMethods(): array {
        return [
            'size' => ['getSize'],
            'ETag' => ['getETag'],
            'content type' => ['getContentType'],
            'last modified' => ['getLastModified'],
        ];
    }

    #[DataProvider('metadataMethods')]
    public function testMetadataFailsClosedForUnsupportedEncryption(string $method): void {
        $this->expectException(UnsupportedEncryptedContent::class);
        $this->makeNode(true, true, false)->{$method}();
    }

    public function testMasterKeyEncryptedMetadataRemainsReadable(): void {
        $node = $this->makeNode(true, true, true);
        self::assertSame(123, $node->getSize());
        self::assertSame('abc123', $node->getETag());
        self::assertSame('text/plain', $node->getContentType());
        self::assertSame(1700000000, $node->getLastModified());
    }

    public function testGetReturnsReadableStream(): void {
        $body = $this->makeNode()->get();
        self::assertIsResource($body);
    }

    public function testGetFailsClosedWhenStreamCannotBeOpened(): void {
        $file = $this->createStub(File::class);
        $file->method('fopen')->willReturn(false);
        $node = new HomeFileNode($file, $this->createStub(IAppConfig::class));
        $this->expectException(FileContentUnavailable::class);
        $node->get();
    }

    public function testMasterKeyEncryptedContentRemainsReadable(): void {
        $body = $this->makeNode(true, true, true)->get();
        self::assertIsResource($body);
    }

    public function testMissingMasterKeyConfigFailsClosed(): void {
        $this->expectException(UnsupportedEncryptedContent::class);
        $this->makeNode(true, true)->get();
    }

    public function testPerUserEncryptedContentIsRejected(): void {
        $this->expectException(UnsupportedEncryptedContent::class);
        $this->makeNode(true, true, false)->get();
    }

    public function testEncryptedContentWithDisabledEncryptionIsRejected(): void {
        $this->expectException(UnsupportedEncryptedContent::class);
        $this->makeNode(true, false, false)->get();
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
