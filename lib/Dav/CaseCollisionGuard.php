<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Dav;

/**
 * Guards DAV collections against case-insensitive name collisions (ADR-0012).
 *
 * Every collection that assembles its children from dynamic names runs its
 * child names through this guard before the tree is emitted, so a backup never
 * contains two entries that would overwrite each other on a case-insensitive
 * target filesystem.
 */
final class CaseCollisionGuard {
    /**
     * Refuses child entries whose names collide on case-insensitive filesystems.
     *
     * Names are compared with Unicode case folding; entries whose folded names
     * are equal (including identical names) would overwrite each other on a
     * case-insensitive target filesystem and therefore fail closed.
     *
     * @param list<array{name: string, collection: bool}> $entries Child entries with their DAV names and node kinds
     * @param string $basePath DAV path of the parent collection relative to the backup root, without trailing slash
     * @throws CaseInsensitiveNameCollision When two entry names are equal ignoring case
     */
    public static function assertNoCollisions(array $entries, string $basePath): void {
        /** @var array<string, array{name: string, collection: bool}> $seen Folded entry name mapped to its first entry */
        $seen = [];
        foreach ($entries as $entry) {
            $folded = mb_strtolower($entry['name'], 'UTF-8');
            if (isset($seen[$folded])) {
                throw new CaseInsensitiveNameCollision(
                    self::entryPath($basePath, $seen[$folded]),
                    self::entryPath($basePath, $entry),
                );
            }
            $seen[$folded] = $entry;
        }
    }

    /**
     * Builds the DAV path of one child entry for collision messages.
     *
     * @param string $basePath DAV path of the parent collection relative to the backup root, without trailing slash
     * @param array{name: string, collection: bool} $entry Child entry whose DAV path is built
     * @return string Child DAV path relative to the backup root; collections carry a trailing slash
     */
    private static function entryPath(string $basePath, array $entry): string {
        return $basePath . '/' . $entry['name'] . ($entry['collection'] ? '/' : '');
    }
}
