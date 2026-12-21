<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\BackupRootCollection;
use OCA\WebdavBackup\Dav\FilesAppCollection;
use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IUserManager;
use PHPUnit\Framework\TestCase;

final class BackupRootCollectionTest extends TestCase {
    private function makeCollection(): BackupRootCollection {
        return new BackupRootCollection(
            $this->createStub(IAppConfig::class),
            $this->createStub(IRootFolder::class),
            $this->createStub(IUserManager::class),
        );
    }

    public function testRootContainsOnlyFilesApp(): void {
        $children = $this->makeCollection()->getChildren();
        self::assertCount(1, $children);
        self::assertInstanceOf(FilesAppCollection::class, $children[0]);
        self::assertSame('files', $children[0]->getName());
    }

    public function testRootName(): void {
        self::assertSame('webdavbackup', $this->makeCollection()->getName());
    }
}
