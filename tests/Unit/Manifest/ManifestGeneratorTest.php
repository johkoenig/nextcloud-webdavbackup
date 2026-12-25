<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Manifest;

use OCA\WebdavBackup\Manifest\ManifestGenerator;
use OCA\WebdavBackup\Manifest\UnsupportedEncryption;
use OCP\Files\Folder;
use OCP\IAppConfig;
use PHPUnit\Framework\TestCase;

/**
 * Verifies O(1) manifest payloads and domain-level encryption refusal.
 */
final class ManifestGeneratorTest extends TestCase {
    public function testGenerateUserReturnsO1Metadata(): void {
        $folder = $this->makeFolder(size: 4567, mtime: 1700000000);
        $payload = $this->decode($this->makeGenerator()->generateUser('alice', $folder));
        self::assertSame(2, $payload['version']);
        self::assertSame(gmdate('Y-m-d\TH:i:s\Z', 1700000000), $payload['generated']);
        self::assertSame('alice', $payload['user']);
        self::assertSame(4567, $payload['totalBytes']);
        self::assertSame(1700000000, $payload['lastModified']);
        self::assertArrayNotHasKey('files', $payload);
    }

    public function testGenerateAppAggregatesUsersAndTotalBytes(): void {
        $userFolders = [
            'bob' => $this->makeFolder(size: 3000, mtime: 1700000001),
            'alice' => $this->makeFolder(size: 1000, mtime: 1700000000),
        ];
        $payload = $this->decode($this->makeGenerator()->generateApp('files', $userFolders));
        self::assertSame(2, $payload['version']);
        self::assertSame('files', $payload['app']);
        self::assertSame(['alice', 'bob'], $payload['users']);
        self::assertSame(4000, $payload['totalBytes']);
        self::assertArrayNotHasKey('totalFiles', $payload);
    }

    public function testGenerateAppFailsClosedForPerUserEncryptedContent(): void {
        $folder = $this->makeFolder(size: 100, mtime: 1700000000);
        $this->expectException(UnsupportedEncryption::class);
        $this->makeGenerator(encryptionEnabled: true, masterKeyEnabled: false)
            ->generateApp('files', ['alice' => $folder]);
    }

    public function testGenerateUserFailsClosedForPerUserEncryptedContent(): void {
        $folder = $this->makeFolder(size: 100, mtime: 1700000000);
        $this->expectException(UnsupportedEncryption::class);
        $this->makeGenerator(encryptionEnabled: true, masterKeyEnabled: false)
            ->generateUser('alice', $folder);
    }

    public function testGenerateUserSucceedsWithMasterKeyEncryption(): void {
        $folder = $this->makeFolder(size: 100, mtime: 1700000000);
        $payload = $this->decode(
            $this->makeGenerator(encryptionEnabled: true, masterKeyEnabled: true)
                ->generateUser('alice', $folder),
        );
        self::assertSame(2, $payload['version']);
        self::assertSame(100, $payload['totalBytes']);
    }

    public function testGenerateUserSucceedsWithoutEncryption(): void {
        $folder = $this->makeFolder(size: 100, mtime: 1700000000);
        $payload = $this->decode(
            $this->makeGenerator(encryptionEnabled: false, masterKeyEnabled: false)
                ->generateUser('alice', $folder),
        );
        self::assertSame(2, $payload['version']);
        self::assertSame(100, $payload['totalBytes']);
    }

    public function testGenerateGlobalSortsAppsAndCountsThem(): void {
        $generator = $this->makeGenerator();
        $payload = $this->decode($generator->generateGlobal(['files', 'dav']));
        self::assertSame(2, $payload['version']);
        self::assertSame(['dav', 'files'], $payload['apps']);
        self::assertSame(2, $payload['appCount']);
        self::assertSame(1700000000, $generator->getLastModified());
    }

    public function testGenerateAppWithNoUsers(): void {
        $payload = $this->decode($this->makeGenerator()->generateApp('files', []));
        self::assertSame(2, $payload['version']);
        self::assertSame([], $payload['users']);
        self::assertSame(0, $payload['totalBytes']);
    }

    /**
     * Creates a generator with deterministic time and encryption configuration.
     *
     * @param bool $encryptionEnabled Whether server-side encryption is enabled
     * @param bool $masterKeyEnabled Whether master-key encryption is enabled
     * @return ManifestGenerator Generator with a fixed timestamp
     */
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

    /**
     * Creates a folder stub with deterministic O(1) metadata.
     *
     * @param int $size Folder size returned by the file cache stub
     * @param int $mtime Folder modification time returned by the stub
     * @param string $name Folder display name returned by the stub
     * @return Folder Configured Nextcloud folder stub
     */
    private function makeFolder(int $size, int $mtime, string $name = 'folder'): Folder {
        $folder = $this->createStub(Folder::class);
        $folder->method('getName')->willReturn($name);
        $folder->method('getSize')->willReturn($size);
        $folder->method('getMTime')->willReturn($mtime);
        return $folder;
    }

    /**
     * Decodes a manifest JSON payload for field-level assertions.
     *
     * @param string $json Encoded manifest payload
     * @return array<string, mixed> Decoded manifest fields
     * @throws \JsonException When the test payload is not valid JSON
     */
    private function decode(string $json): array {
        $payload = json_decode($json, true, 512, JSON_THROW_ON_ERROR);
        self::assertIsArray($payload);
        return $payload;
    }
}
