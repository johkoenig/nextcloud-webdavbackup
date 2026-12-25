<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Dav;

use OCP\Files\Folder;
use OCP\IAppConfig;
use Sabre\DAV\Exception\Forbidden;

/**
 * Generates O(1) backup manifests from Nextcloud file-cache metadata.
 *
 * Manifest version 2 contains only metadata that is available in O(1)
 * from the file cache (folder size, folder mtime). No recursive tree
 * walk and no file content reads are performed, so generation stays
 * cheap even for very large user trees (issue #68).
 */
final class ManifestGenerator {
    private readonly string $generatedAt;
    private readonly int $lastModified;

    public function __construct(
        private readonly IAppConfig $config,
        ?int $timestamp = null,
    ) {
        $this->lastModified = $timestamp ?? time();
        $this->generatedAt = gmdate('Y-m-d\TH:i:s\Z', $this->lastModified);
    }

    public function getLastModified(): int {
        return $this->lastModified;
    }

    /**
     * @param list<string> $appIds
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
     * @param array<string, Folder> $userFolders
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
     * Refuses manifest generation when server-side encryption is enabled
     * with per-user keys: folder sizes then reflect ciphertext bytes and
     * would misrepresent the backup data volume. When encryption is
     * disabled entirely or uses a master key, metadata reads are safe.
     */
    private function assertReadableEncryption(): void {
        $encryptionEnabled = $this->config->getValueBool('core', 'encryption_enabled');
        $masterKey = $this->config->getValueBool('encryption', 'useMasterKey', false);
        if ($encryptionEnabled && !$masterKey) {
            throw new UnsupportedEncryptedContent();
        }
    }

    /**
     * @param array<string, mixed> $payload
     */
    private function encode(array $payload): string {
        try {
            $json = json_encode($payload, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
        } catch (\JsonException $exception) {
            throw new Forbidden('Could not encode manifest JSON', 0, $exception);
        }
        return $json . "\n";
    }
}
