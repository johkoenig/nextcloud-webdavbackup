<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\CaseInsensitiveNameCollision;
use OCA\WebdavBackup\Dav\HomeDirectoryNode;
use OCA\WebdavBackup\Dav\ManifestNode;
use OCA\WebdavBackup\Dav\UserHomeCollection;
use OCP\Files\Folder;
use OCP\IAppConfig;
use PHPUnit\Framework\TestCase;
use Sabre\DAV\Exception\Forbidden;

/** Verifies per-user home collection entries and write refusal. */
final class UserHomeCollectionTest extends TestCase {
    /**
     * Builds an empty per-user home collection.
     *
     * @return UserHomeCollection Home collection backed by an empty folder stub
     */
    private function makeNode(): UserHomeCollection {
        $folder = $this->createStub(Folder::class);
        $folder->method('getMTime')->willReturn(1700000000);
        $folder->method('getDirectoryListing')->willReturn([]);
        return new UserHomeCollection($folder, 'alice', $this->createStub(IAppConfig::class), 'files/alice');
    }

    public function testNameAndLastModified(): void {
        $node = $this->makeNode();
        self::assertSame('alice', $node->getName());
        self::assertSame(1700000000, $node->getLastModified());
    }

    public function testContainsDataCollectionAndManifest(): void {
        $children = $this->makeNode()->getChildren();
        self::assertCount(2, $children);
        self::assertInstanceOf(HomeDirectoryNode::class, $children[0]);
        self::assertSame('data', $children[0]->getName());
        self::assertInstanceOf(ManifestNode::class, $children[1]);
        self::assertSame('manifest.json', $children[1]->getName());
    }

    public function testDataCollectionIsAvailableByName(): void {
        $child = $this->makeNode()->getChild('data');
        self::assertInstanceOf(HomeDirectoryNode::class, $child);
        self::assertSame('data', $child->getName());
    }

    public function testManifestIsAvailableByName(): void {
        $child = $this->makeNode()->getChild('manifest.json');
        self::assertInstanceOf(ManifestNode::class, $child);
    }

    public function testCreateFileIsForbidden(): void {
        $this->expectException(Forbidden::class);
        $this->makeNode()->createFile('new.txt');
    }

    public function testCreateDirectoryIsForbidden(): void {
        $this->expectException(Forbidden::class);
        $this->makeNode()->createDirectory('newdir');
    }

    public function testDeleteIsForbidden(): void {
        $this->expectException(Forbidden::class);
        $this->makeNode()->delete();
    }

    public function testSetNameIsForbidden(): void {
        $this->expectException(Forbidden::class);
        $this->makeNode()->setName('renamed');
    }

    public function testDataCollectionCollisionMessageCarriesTheFullThreadedPath(): void {
        $collidingA = $this->createStub(Folder::class);
        $collidingA->method('getName')->willReturn('Documents');
        $collidingB = $this->createStub(Folder::class);
        $collidingB->method('getName')->willReturn('documents');
        $folder = $this->createStub(Folder::class);
        $folder->method('getDirectoryListing')->willReturn([$collidingA, $collidingB]);
        $node = new UserHomeCollection($folder, 'alice', $this->createStub(IAppConfig::class), 'files/alice');

        $dataNode = $node->getChildren()[0];
        self::assertInstanceOf(HomeDirectoryNode::class, $dataNode);
        $this->expectException(CaseInsensitiveNameCollision::class);
        $this->expectExceptionMessage('files/alice/data/Documents/');
        $this->expectExceptionMessage('files/alice/data/documents/');
        $dataNode->getChildren();
    }
}
