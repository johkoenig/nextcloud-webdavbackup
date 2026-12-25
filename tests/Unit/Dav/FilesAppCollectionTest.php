<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\FilesAppCollection;
use OCA\WebdavBackup\Dav\ManifestNode;
use OCA\WebdavBackup\Dav\UserHomeCollection;
use OCP\Files\Folder;
use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IUser;
use OCP\IUserManager;
use PHPUnit\Framework\TestCase;

final class FilesAppCollectionTest extends TestCase {
    private function makeCollection(string $usersJson): FilesAppCollection {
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
            $folder->method('getDirectoryListing')->willReturn([]);
            return $folder;
        });

        return new FilesAppCollection($config, $rootFolder, $userManager);
    }

    public function testListsManifestAndConfiguredHomesAndSkipsDeletedAndDisabledUsers(): void {
        $children = $this->makeCollection('["alice","bob","gone","disabled"]')->getChildren();
        self::assertCount(3, $children);
        self::assertInstanceOf(ManifestNode::class, $children[0]);
        self::assertContainsOnlyInstancesOf(UserHomeCollection::class, array_slice($children, 1));
        self::assertSame('alice', $children[1]->getName());
        self::assertSame('bob', $children[2]->getName());
    }

    public function testEmptyConfigExposesOnlyAppManifest(): void {
        $children = $this->makeCollection('')->getChildren();
        self::assertCount(1, $children);
        self::assertInstanceOf(ManifestNode::class, $children[0]);
    }

    public function testInvalidJsonExposesOnlyAppManifest(): void {
        $children = $this->makeCollection('{invalid')->getChildren();
        self::assertCount(1, $children);
        self::assertInstanceOf(ManifestNode::class, $children[0]);
    }

    public function testNonArrayJsonExposesOnlyAppManifest(): void {
        $children = $this->makeCollection('"alice"')->getChildren();
        self::assertCount(1, $children);
        self::assertInstanceOf(ManifestNode::class, $children[0]);
    }

    public function testNonStringEntriesAreIgnored(): void {
        $children = $this->makeCollection('["alice", 42, null, ""]')->getChildren();
        self::assertCount(2, $children);
        self::assertInstanceOf(ManifestNode::class, $children[0]);
        self::assertSame('alice', $children[1]->getName());
    }

    public function testAppManifestIsAvailableByName(): void {
        $child = $this->makeCollection('')->getChild('manifest.json');
        self::assertInstanceOf(ManifestNode::class, $child);
    }

    public function testAppName(): void {
        self::assertSame('files', $this->makeCollection('')->getName());
    }
}
