<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\BackupRootCollection;
use OCA\WebdavBackup\Dav\HomeDirectoryNode;
use OCP\Files\Folder;
use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IUser;
use OCP\IUserManager;
use PHPUnit\Framework\TestCase;

final class BackupRootCollectionTest extends TestCase {
    private function makeCollection(string $usersJson): BackupRootCollection {
        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueString')->willReturnMap([
            ['webdavbackup', 'exposed_home_users', '', false, $usersJson],
        ]);

        $userManager = $this->createStub(IUserManager::class);
        $userManager->method('get')->willReturnCallback(function (string $uid): ?IUser {
            if ($uid === 'gone') {
                return null;
            }
            $user = $this->createStub(IUser::class);
            $user->method('isEnabled')->willReturn($uid !== 'disabled');
            return $user;
        });

        $rootFolder = $this->createStub(IRootFolder::class);
        $rootFolder->method('getUserFolder')->willReturnCallback(function (string $uid): Folder {
            $folder = $this->createStub(Folder::class);
            $folder->method('getMTime')->willReturn(1700000000);
            return $folder;
        });

        return new BackupRootCollection($config, $rootFolder, $userManager);
    }

    public function testListsConfiguredHomesAndSkipsDeletedAndDisabledUsers(): void {
        $children = $this->makeCollection('["alice","bob","gone","disabled"]')->getChildren();
        self::assertCount(2, $children);
        self::assertContainsOnlyInstancesOf(HomeDirectoryNode::class, $children);
        self::assertSame('alice', $children[0]->getName());
        self::assertSame('bob', $children[1]->getName());
    }

    public function testEmptyConfigExposesNothing(): void {
        self::assertSame([], $this->makeCollection('')->getChildren());
    }

    public function testInvalidJsonExposesNothing(): void {
        self::assertSame([], $this->makeCollection('{invalid')->getChildren());
    }

    public function testNonStringEntriesAreIgnored(): void {
        $children = $this->makeCollection('["alice", 42, null, ""]')->getChildren();
        self::assertCount(1, $children);
        self::assertSame('alice', $children[0]->getName());
    }

    public function testRootName(): void {
        self::assertSame('webdavbackup', $this->makeCollection('')->getName());
    }
}
