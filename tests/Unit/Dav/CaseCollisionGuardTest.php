<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\CaseCollisionGuard;
use OCA\WebdavBackup\Dav\CaseInsensitiveNameCollision;
use PHPUnit\Framework\TestCase;

/** Verifies the shared case-insensitive collision guard. */
final class CaseCollisionGuardTest extends TestCase {
    public function testDistinctNamesPass(): void {
        CaseCollisionGuard::assertNoCollisions([
            ['name' => 'Documents', 'collection' => true],
            ['name' => 'documents-archive', 'collection' => true],
            ['name' => 'manifest.json', 'collection' => false],
        ], 'files/testuser1/data');
        $this->addToAssertionCount(1);
    }

    public function testFolderCollisionNamesBothPathsWithTrailingSlashes(): void {
        $this->expectException(CaseInsensitiveNameCollision::class);
        $this->expectExceptionMessage('files/testuser1/data/Documents/');
        $this->expectExceptionMessage('files/testuser1/data/documents/');
        CaseCollisionGuard::assertNoCollisions([
            ['name' => 'Documents', 'collection' => true],
            ['name' => 'documents', 'collection' => true],
        ], 'files/testuser1/data');
    }

    public function testFileCollisionNamesPathsWithoutTrailingSlash(): void {
        $this->expectException(CaseInsensitiveNameCollision::class);
        $this->expectExceptionMessage('files/testuser1/data/Readme.txt');
        $this->expectExceptionMessage('files/testuser1/data/README.TXT');
        CaseCollisionGuard::assertNoCollisions([
            ['name' => 'Readme.txt', 'collection' => false],
            ['name' => 'README.TXT', 'collection' => false],
        ], 'files/testuser1/data');
    }

    public function testMixedFileAndCollectionCollisionMarksOnlyTheCollection(): void {
        $this->expectException(CaseInsensitiveNameCollision::class);
        $this->expectExceptionMessage('files/manifest.json');
        $this->expectExceptionMessage('files/Manifest.JSON/');
        CaseCollisionGuard::assertNoCollisions([
            ['name' => 'manifest.json', 'collection' => false],
            ['name' => 'Manifest.JSON', 'collection' => true],
        ], 'files');
    }

    public function testUnicodeCaseFoldingIsDetected(): void {
        $this->expectException(CaseInsensitiveNameCollision::class);
        CaseCollisionGuard::assertNoCollisions([
            ['name' => 'Ärger', 'collection' => true],
            ['name' => 'ärger', 'collection' => true],
        ], 'files/testuser1/data');
    }

    public function testIdenticalNamesAreAlsoRefused(): void {
        $this->expectException(CaseInsensitiveNameCollision::class);
        CaseCollisionGuard::assertNoCollisions([
            ['name' => 'data', 'collection' => true],
            ['name' => 'data', 'collection' => true],
        ], 'files/testuser1');
    }
}
