<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Dav;

use OCP\Files\File;
use OCP\Files\Folder;
use OCP\IAppConfig;
use Sabre\DAV\Exception\Forbidden;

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
            'version' => 1,
            'generated' => $this->generatedAt,
            'apps' => $appIds,
            'appCount' => count($appIds),
        ]);
    }

    /**
     * @param array<string, Folder> $userFolders
     */
    public function generateApp(string $appId, array $userFolders): string {
        $users = [];
        $totalFiles = 0;
        $totalBytes = 0;
        foreach ($userFolders as $uid => $folder) {
            $users[] = (string)$uid;
            $summary = $this->summarize($folder);
            $totalFiles += $summary['files'];
            $totalBytes += $summary['bytes'];
        }
        sort($users);
        return $this->encode([
            'version' => 1,
            'generated' => $this->generatedAt,
            'app' => $appId,
            'users' => $users,
            'totalFiles' => $totalFiles,
            'totalBytes' => $totalBytes,
        ]);
    }

    public function generateUser(string $uid, Folder $folder): string {
        return $this->encode([
            'version' => 1,
            'generated' => $this->generatedAt,
            'user' => $uid,
            'files' => $this->inventory($folder),
        ]);
    }

    /**
     * @return array{files: int, bytes: int}
     */
    private function summarize(Folder $folder): array {
        $files = 0;
        $bytes = 0;
        foreach ($folder->getDirectoryListing() as $node) {
            if ($node instanceof Folder) {
                $summary = $this->summarize($node);
                $files += $summary['files'];
                $bytes += $summary['bytes'];
                continue;
            }
            if (!$node instanceof File) {
                throw new Forbidden('Unsupported node type in manifest inventory');
            }
            if ($node->isEncrypted() && !$this->canDecrypt()) {
                throw new UnsupportedEncryptedContent();
            }
            $files++;
            $bytes += (int)$node->getSize();
        }
        return ['files' => $files, 'bytes' => $bytes];
    }

    private function canDecrypt(): bool {
        return $this->config->getValueBool('core', 'encryption_enabled')
            && $this->config->getValueBool('encryption', 'useMasterKey', false);
    }

    /**
     * @return list<array{path: string, id: int, etag: string, sha256: string, size: int, mtime: int}>
     */
    private function inventory(Folder $folder): array {
        $entries = [];
        $this->collectInventory($folder, '', $entries);
        usort($entries, static fn (array $left, array $right): int => strcmp($left['path'], $right['path']));
        return $entries;
    }

    /**
     * @param list<array{path: string, id: int, etag: string, sha256: string, size: int, mtime: int}> $entries
     */
    private function collectInventory(Folder $folder, string $prefix, array &$entries): void {
        foreach ($folder->getDirectoryListing() as $node) {
            $name = $node->getName();
            $path = $prefix === '' ? $name : $prefix . '/' . $name;
            if ($node instanceof Folder) {
                $this->collectInventory($node, $path, $entries);
                continue;
            }
            if (!$node instanceof File) {
                throw new Forbidden('Unsupported node type in manifest inventory');
            }

            $file = new HomeFileNode($node, $this->config);
            $stream = $file->get();
            if (!is_resource($stream)) {
                throw new Forbidden('Could not read file for manifest inventory');
            }
            $context = hash_init('sha256');
            try {
                $size = hash_update_stream($context, $stream);
            } finally {
                fclose($stream);
            }
            if ($size !== $file->getSize()) {
                throw new Forbidden('File size changed during manifest inventory');
            }
            $etag = $file->getETag();
            if ($etag === null || $etag === '') {
                throw new Forbidden('File has no ETag for manifest inventory');
            }
            $entries[] = [
                'path' => 'data/' . $path,
                'id' => $node->getId(),
                'etag' => $etag,
                'sha256' => hash_final($context),
                'size' => $size,
                'mtime' => $file->getLastModified(),
            ];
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
