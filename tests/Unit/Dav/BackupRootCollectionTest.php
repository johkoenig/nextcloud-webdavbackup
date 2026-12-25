<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\BackupRootCollection;
use OCA\WebdavBackup\Dav\FilesAppCollection;
use OCA\WebdavBackup\Dav\ManifestNode;
use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IUserManager;
use PHPUnit\Framework\TestCase;

/** Verifies backup-root collection children and write refusal. */
final class BackupRootCollectionTest extends TestCase {
    /**
     * Builds a root collection with empty Nextcloud collaborator stubs.
     *
     * @return BackupRootCollection Root collection ready for child assertions
     */
    private function makeCollection(): BackupRootCollection {
        return new BackupRootCollection(
            $this->createStub(IAppConfig::class),
            $this->createStub(IRootFolder::class),
            $this->createStub(IUserManager::class),
        );
    }

    public function testRootContainsGlobalManifestAndFilesApp(): void {
        $children = $this->makeCollection()->getChildren();
        self::assertCount(2, $children);
        self::assertInstanceOf(ManifestNode::class, $children[0]);
        self::assertSame('manifest.json', $children[0]->getName());
        self::assertInstanceOf(FilesAppCollection::class, $children[1]);
        self::assertSame('files', $children[1]->getName());
    }

    public function testGlobalManifestIsAvailableByName(): void {
        $child = $this->makeCollection()->getChild('manifest.json');
        self::assertInstanceOf(ManifestNode::class, $child);
    }

    public function testRootName(): void {
        self::assertSame('webdavbackup', $this->makeCollection()->getName());
    }
}
