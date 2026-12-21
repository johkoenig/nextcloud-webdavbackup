<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\HomeDirectoryNode;
use OCA\WebdavBackup\Dav\UserHomeCollection;
use OCP\Files\Folder;
use OCP\IAppConfig;
use PHPUnit\Framework\TestCase;
use Sabre\DAV\Exception\Forbidden;

final class UserHomeCollectionTest extends TestCase {
    private function makeNode(): UserHomeCollection {
        $folder = $this->createStub(Folder::class);
        $folder->method('getMTime')->willReturn(1700000000);
        return new UserHomeCollection($folder, 'alice', $this->createStub(IAppConfig::class));
    }

    public function testNameAndLastModified(): void {
        $node = $this->makeNode();
        self::assertSame('alice', $node->getName());
        self::assertSame(1700000000, $node->getLastModified());
    }

    public function testContainsOnlyDataCollection(): void {
        $children = $this->makeNode()->getChildren();
        self::assertCount(1, $children);
        self::assertInstanceOf(HomeDirectoryNode::class, $children[0]);
        self::assertSame('data', $children[0]->getName());
    }

    public function testDataCollectionIsAvailableByName(): void {
        $child = $this->makeNode()->getChild('data');
        self::assertInstanceOf(HomeDirectoryNode::class, $child);
        self::assertSame('data', $child->getName());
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
}
