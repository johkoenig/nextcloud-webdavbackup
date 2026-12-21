<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\ManifestGenerator;
use OCA\WebdavBackup\Dav\UnsupportedEncryptedContent;
use OCP\Files\File;
use OCP\Files\Folder;
use OCP\Files\Node;
use OCP\IAppConfig;
use PHPUnit\Framework\TestCase;
use Sabre\DAV\Exception\Forbidden;

final class ManifestGeneratorTest extends TestCase {
    public function testGenerateUserInventoriesRecursivelyAndSortsFiles(): void {
        $documents = $this->makeFolder([
            $this->makeFile('a.txt', 'hello world', 12345, 'etag-a'),
        ], 'documents');
        $folder = $this->makeFolder([
            $this->makeFile('z.txt', 'z', 67890, 'etag-z'),
            $documents,
            $this->makeFolder([]),
        ]);

        $payload = $this->decode($this->makeGenerator()->generateUser('alice', $folder));
        self::assertSame(1, $payload['version']);
        self::assertSame(gmdate('Y-m-d\TH:i:s\Z', 1700000000), $payload['generated']);
        self::assertSame('alice', $payload['user']);
        self::assertCount(2, $payload['files']);
        self::assertSame('data/documents/a.txt', $payload['files'][0]['path']);
        self::assertSame([
            'path' => 'data/documents/a.txt',
            'id' => 12345,
            'etag' => 'etag-a',
            'sha256' => hash('sha256', 'hello world'),
            'size' => 11,
            'mtime' => 1700000000,
        ], $payload['files'][0]);
        self::assertSame('data/z.txt', $payload['files'][1]['path']);
        self::assertSame(hash('sha256', 'z'), $payload['files'][1]['sha256']);
    }

    public function testGenerateAppAggregatesUsersAndTotals(): void {
        $userFolders = [
            'bob' => $this->makeFolder([$this->makeFile('b.txt', 'abc', readable: false)]),
            'alice' => $this->makeFolder([]),
        ];
        $payload = $this->decode($this->makeGenerator()->generateApp('files', $userFolders));
        self::assertSame(1, $payload['version']);
        self::assertSame('files', $payload['app']);
        self::assertSame(['alice', 'bob'], $payload['users']);
        self::assertSame(1, $payload['totalFiles']);
        self::assertSame(3, $payload['totalBytes']);
    }

    public function testGenerateAppFailsClosedForPerUserEncryptedContent(): void {
        $folder = $this->makeFolder([$this->makeFile('secret.txt', 'plaintext', encrypted: true)]);
        $this->expectException(UnsupportedEncryptedContent::class);
        $this->makeGenerator(true, false)->generateApp('files', ['alice' => $folder]);
    }

    public function testGenerateGlobalSortsAppsAndCountsThem(): void {
        $generator = $this->makeGenerator();
        $payload = $this->decode($generator->generateGlobal(['files', 'dav']));
        self::assertSame(1, $payload['version']);
        self::assertSame(['dav', 'files'], $payload['apps']);
        self::assertSame(2, $payload['appCount']);
        self::assertSame(1700000000, $generator->getLastModified());
    }

    public function testPerUserEncryptedContentFailsClosed(): void {
        $folder = $this->makeFolder([$this->makeFile('secret.txt', 'plaintext', 12345, 'etag', null, true)]);
        $this->expectException(UnsupportedEncryptedContent::class);
        $this->makeGenerator(true, false)->generateUser('alice', $folder);
    }

    public function testMasterKeyEncryptedContentIsHashedAsPlaintext(): void {
        $folder = $this->makeFolder([$this->makeFile('secret.txt', 'plaintext', 12345, 'etag', null, true)]);
        $payload = $this->decode($this->makeGenerator(true, true)->generateUser('alice', $folder));
        self::assertSame(hash('sha256', 'plaintext'), $payload['files'][0]['sha256']);
    }

    public function testSizeMismatchFailsClosed(): void {
        $folder = $this->makeFolder([$this->makeFile('a.txt', 'abc', 12345, 'etag', 999)]);
        $this->expectException(Forbidden::class);
        $this->expectExceptionMessage('File size changed during manifest inventory');
        $this->makeGenerator()->generateUser('alice', $folder);
    }

    public function testMissingEtagFailsClosed(): void {
        $folder = $this->makeFolder([$this->makeFile('a.txt', 'abc', 12345, '')]);
        $this->expectException(Forbidden::class);
        $this->expectExceptionMessage('File has no ETag for manifest inventory');
        $this->makeGenerator()->generateUser('alice', $folder);
    }

    public function testInvalidStreamFailsClosed(): void {
        $file = $this->makeFile('a.txt', 'abc', readable: false);
        $folder = $this->makeFolder([$file]);
        $this->expectException(Forbidden::class);
        $this->expectExceptionMessage('Could not read file for manifest inventory');
        $this->makeGenerator()->generateUser('alice', $folder);
    }

    public function testUnsupportedNodeTypeFailsClosed(): void {
        $node = $this->createStub(Node::class);
        $node->method('getName')->willReturn('unsupported');
        $folder = $this->makeFolder([$node]);
        $this->expectException(Forbidden::class);
        $this->expectExceptionMessage('Unsupported node type in manifest inventory');
        $this->makeGenerator()->generateUser('alice', $folder);
    }

    public function testInvalidUtf8FailsClosed(): void {
        $folder = $this->makeFolder([$this->makeFile("invalid-\xB1\x31", 'abc')]);
        $this->expectException(Forbidden::class);
        $this->expectExceptionMessage('Could not encode manifest JSON');
        $this->makeGenerator()->generateUser('alice', $folder);
    }

    private function makeGenerator(bool $encryptionEnabled = false, bool $masterKeyEnabled = false): ManifestGenerator {
        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueBool')->willReturnCallback(
            static fn (string $app, string $key, bool $default = false): bool => match (true) {
                $app === 'core' && $key === 'encryption_enabled' => $encryptionEnabled,
                $app === 'encryption' && $key === 'useMasterKey' => $masterKeyEnabled,
                default => $default,
            },
        );
        return new ManifestGenerator($config, 1700000000);
    }

    private function makeFile(
        string $name,
        string $content,
        int $id = 12345,
        string $etag = 'abc123',
        ?int $size = null,
        bool $encrypted = false,
        bool $readable = true,
    ): File {
        $file = $this->createStub(File::class);
        $file->method('getName')->willReturn($name);
        $file->method('getId')->willReturn($id);
        $file->method('getSize')->willReturn($size ?? strlen($content));
        $file->method('getEtag')->willReturn($etag);
        $file->method('getMTime')->willReturn(1700000000);
        $file->method('getMimeType')->willReturn('text/plain');
        $file->method('isEncrypted')->willReturn($encrypted);
        $file->method('fopen')->willReturnCallback(static function () use ($content, $readable) {
            if (!$readable) {
                return false;
            }
            $stream = fopen('php://memory', 'r+');
            if (!is_resource($stream)) {
                return false;
            }
            fwrite($stream, $content);
            rewind($stream);
            return $stream;
        });
        return $file;
    }

    /**
     * @param list<Node> $nodes
     */
    private function makeFolder(array $nodes, string $name = 'folder'): Folder {
        $folder = $this->createStub(Folder::class);
        $folder->method('getName')->willReturn($name);
        $folder->method('getDirectoryListing')->willReturn($nodes);
        $folder->method('getMTime')->willReturn(1700000000);
        return $folder;
    }

    /**
     * @return array<string, mixed>
     */
    private function decode(string $json): array {
        $payload = json_decode($json, true, 512, JSON_THROW_ON_ERROR);
        self::assertIsArray($payload);
        return $payload;
    }
}
