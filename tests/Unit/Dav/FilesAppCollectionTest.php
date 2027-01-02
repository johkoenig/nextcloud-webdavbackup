<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\CaseInsensitiveNameCollision;
use OCA\WebdavBackup\Dav\FilesAppCollection;
use OCA\WebdavBackup\Dav\HomeDirectoryNode;
use OCA\WebdavBackup\Dav\InvalidExposedHomeUsersConfiguration;
use OCA\WebdavBackup\Dav\ManifestNode;
use OCA\WebdavBackup\Dav\UserHomeCollection;
use OCP\Files\Folder;
use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IUser;
use OCP\IUserManager;
use PHPUnit\Framework\TestCase;

/**
 * Verifies exposed-home filtering and fail-closed configuration handling.
 */
final class FilesAppCollectionTest extends TestCase {
    /**
     * Creates a collection with synthetic configuration and user boundaries.
     *
     * @param string $usersJson Raw exposed_home_users configuration value
     * @return FilesAppCollection Collection wired to synthetic Nextcloud stubs
     */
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

        return new FilesAppCollection($config, $rootFolder, $userManager, FilesAppCollection::NAME);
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

    public function testInvalidJsonFailsClosed(): void {
        $this->expectException(InvalidExposedHomeUsersConfiguration::class);
        $this->makeCollection('{invalid')->getChildren();
    }

    public function testNonArrayJsonFailsClosed(): void {
        $this->expectException(InvalidExposedHomeUsersConfiguration::class);
        $this->makeCollection('"alice"')->getChildren();
    }

    public function testNonStringEntriesFailClosed(): void {
        $this->expectException(InvalidExposedHomeUsersConfiguration::class);
        $this->makeCollection('["alice", 42, null, ""]')->getChildren();
    }

    public function testAppManifestIsAvailableByName(): void {
        $child = $this->makeCollection('')->getChild('manifest.json');
        self::assertInstanceOf(ManifestNode::class, $child);
    }

    public function testAppName(): void {
        self::assertSame('files', $this->makeCollection('')->getName());
    }

    public function testUserHomeNameCollidingWithAppManifestFailsClosed(): void {
        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueString')->willReturnMap([
            ['webdavbackup', 'exposed_home_users', '', false, '["Manifest.JSON"]'],
        ]);

        $userManager = $this->createStub(IUserManager::class);
        $user = $this->createStub(IUser::class);
        $user->method('isEnabled')->willReturn(true);
        $userManager->method('get')->willReturn($user);

        $rootFolder = $this->createStub(IRootFolder::class);
        $rootFolder->method('getUserFolder')->willReturn($this->createStub(Folder::class));

        $collection = new FilesAppCollection($config, $rootFolder, $userManager, FilesAppCollection::NAME);

        $this->expectException(CaseInsensitiveNameCollision::class);
        $this->expectExceptionMessage('files/manifest.json');
        $this->expectExceptionMessage('files/Manifest.JSON/');
        $collection->getChildren();
    }

    public function testUserHomeCollisionMessageCarriesTheFullThreadedPath(): void {
        $config = $this->createStub(IAppConfig::class);
        $config->method('getValueString')->willReturnMap([
            ['webdavbackup', 'exposed_home_users', '', false, '["alice"]'],
        ]);

        $userManager = $this->createStub(IUserManager::class);
        $user = $this->createStub(IUser::class);
        $user->method('isEnabled')->willReturn(true);
        $userManager->method('get')->willReturn($user);

        $collidingA = $this->createStub(Folder::class);
        $collidingA->method('getName')->willReturn('Documents');
        $collidingB = $this->createStub(Folder::class);
        $collidingB->method('getName')->willReturn('documents');
        $homeFolder = $this->createStub(Folder::class);
        $homeFolder->method('getDirectoryListing')->willReturn([$collidingA, $collidingB]);

        $rootFolder = $this->createStub(IRootFolder::class);
        $rootFolder->method('getUserFolder')->willReturn($homeFolder);

        $collection = new FilesAppCollection($config, $rootFolder, $userManager, FilesAppCollection::NAME);
        $userHome = $collection->getChildren()[1];
        self::assertInstanceOf(UserHomeCollection::class, $userHome);

        $dataNode = $userHome->getChildren()[0];
        self::assertInstanceOf(HomeDirectoryNode::class, $dataNode);
        $this->expectException(CaseInsensitiveNameCollision::class);
        $this->expectExceptionMessage('files/alice/data/Documents/');
        $this->expectExceptionMessage('files/alice/data/documents/');
        $dataNode->getChildren();
    }
}
