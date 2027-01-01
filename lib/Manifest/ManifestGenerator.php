<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Manifest;

use OCP\Files\Folder;
use OCP\IAppConfig;

/**
 * Generates O(1) backup manifests from Nextcloud file-cache metadata.
 *
 * Manifest version 2 contains only metadata that is available in O(1)
 * from the file cache (folder size, folder mtime). No recursive tree
 * walk and no file content reads are performed, so generation stays
 * cheap even for very large user trees (issue #68). Domain exceptions
 * are translated to the public DAV contract by the adapter layer.
 */
final class ManifestGenerator {
    /**
     * ISO-8601 UTC timestamp embedded in every generated manifest.
     *
     * @var string
     */
    private readonly string $generatedAt;

    /**
     * Unix timestamp shared with DAV response metadata.
     *
     * @var int
     */
    private readonly int $lastModified;

    /**
     * Creates a generator with one consistent timestamp per instance.
     *
     * @param IAppConfig $config Nextcloud configuration used for the encryption check
     * @param int|null $timestamp Optional fixed Unix timestamp for deterministic tests
     */
    public function __construct(
        private readonly IAppConfig $config,
        ?int $timestamp = null,
    ) {
        $this->lastModified = $timestamp ?? time();
        $this->generatedAt = gmdate('Y-m-d\TH:i:s\Z', $this->lastModified);
    }

    /**
     * Returns the Unix timestamp associated with this generator instance.
     *
     * @return int Unix timestamp used for generated manifests
     */
    public function getLastModified(): int {
        return $this->lastModified;
    }

    /**
     * Generates the global manifest from technical application IDs.
     *
     * @param list<string> $appIds Technical application IDs included in the manifest
     * @return string Pretty-printed global manifest JSON with a trailing newline
     * @throws ManifestEncodingException When the payload cannot be encoded as JSON
     */
    public function generateGlobal(array $appIds): string {
        sort($appIds);
        return $this->encode([
            'version' => 2,
            'generated' => $this->generatedAt,
            'apps' => $appIds,
            'appCount' => count($appIds),
        ]);
    }

    /**
     * Generates one application manifest from O(1) folder metadata.
     *
     * @param string $appId Technical application ID included in the manifest
     * @param array<int|string, Folder> $userFolders User IDs mapped to Nextcloud folders
     * @return string Pretty-printed application manifest JSON with a trailing newline
     * @throws UnsupportedEncryption When per-user encryption makes folder sizes unsafe
     * @throws ManifestEncodingException When the payload cannot be encoded as JSON
     */
    public function generateApp(string $appId, array $userFolders): string {
        $this->assertReadableEncryption();
        $users = [];
        $totalBytes = 0;
        foreach ($userFolders as $uid => $folder) {
            $users[] = (string)$uid;
            $totalBytes += (int)$folder->getSize();
        }
        sort($users);
        return $this->encode([
            'version' => 2,
            'generated' => $this->generatedAt,
            'app' => $appId,
            'users' => $users,
            'totalBytes' => $totalBytes,
        ]);
    }

    /**
     * Generates one user manifest from O(1) folder metadata.
     *
     * @param string $uid Nextcloud user ID included in the manifest
     * @param Folder $folder Nextcloud folder supplying size and modification time
     * @return string Pretty-printed user manifest JSON with a trailing newline
     * @throws UnsupportedEncryption When per-user encryption makes folder sizes unsafe
     * @throws ManifestEncodingException When the payload cannot be encoded as JSON
     */
    public function generateUser(string $uid, Folder $folder): string {
        $this->assertReadableEncryption();
        return $this->encode([
            'version' => 2,
            'generated' => $this->generatedAt,
            'user' => $uid,
            'totalBytes' => (int)$folder->getSize(),
            'lastModified' => $folder->getMTime(),
        ]);
    }

    /**
     * Refuses metadata generation when per-user encryption would expose ciphertext sizes.
     *
     * @throws UnsupportedEncryption When encryption is enabled without the master key
     */
    private function assertReadableEncryption(): void {
        $encryptionEnabled = $this->config->getValueBool('core', 'encryption_enabled');
        $masterKey = $this->config->getValueBool('encryption', 'useMasterKey', false);
        if ($encryptionEnabled && !$masterKey) {
            throw new UnsupportedEncryption('Encrypted content is not supported in the current key mode');
        }
    }

    /**
     * Encodes a manifest payload without changing its field order or formatting.
     *
     * @param array<string, mixed> $payload Ordered manifest fields to encode
     * @return string Pretty-printed JSON with unescaped slashes and Unicode plus a trailing newline
     * @throws ManifestEncodingException When JSON encoding fails
     */
    private function encode(array $payload): string {
        try {
            $json = json_encode($payload, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
        } catch (\JsonException $exception) {
            throw new ManifestEncodingException($exception);
        }
        return $json . "\n";
    }
}
