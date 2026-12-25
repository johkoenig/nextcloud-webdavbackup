<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\HomeDirectoryNode;
use OCA\WebdavBackup\Dav\HomeFileNode;
use OCP\Files\File;
use OCP\Files\Folder;
use OCP\IAppConfig;
use PHPUnit\Framework\TestCase;
use Sabre\DAV\Exception\Forbidden;
use Sabre\DAV\Exception\NotFound;

/** Verifies read-only home-directory node behavior. */
final class HomeDirectoryNodeTest extends TestCase {
    /**
     * Builds a directory node with one synthetic child file and folder.
     *
     * @return HomeDirectoryNode Directory node backed by folder stubs
     */
    private function makeNode(): HomeDirectoryNode {
        $childFolder = $this->createStub(Folder::class);
        $childFolder->method('getName')->willReturn('subdir');
        $childFile = $this->createStub(File::class);
        $childFile->method('getName')->willReturn('a.txt');

        $folder = $this->createStub(Folder::class);
        $folder->method('getDirectoryListing')->willReturn([$childFolder, $childFile]);
        $folder->method('getMTime')->willReturn(1700000000);

        return new HomeDirectoryNode($folder, 'data', $this->createStub(IAppConfig::class));
    }

    public function testNameAndLastModified(): void {
        $node = $this->makeNode();
        self::assertSame('data', $node->getName());
        self::assertSame(1700000000, $node->getLastModified());
    }

    public function testChildrenAreWrappedByType(): void {
        $children = $this->makeNode()->getChildren();
        self::assertCount(2, $children);
        self::assertInstanceOf(HomeDirectoryNode::class, $children[0]);
        self::assertInstanceOf(HomeFileNode::class, $children[1]);
        self::assertSame('subdir', $children[0]->getName());
        self::assertSame('a.txt', $children[1]->getName());
    }

    public function testGetChildFindsExistingChild(): void {
        $child = $this->makeNode()->getChild('a.txt');
        self::assertInstanceOf(HomeFileNode::class, $child);
    }

    public function testGetChildThrowsOnMissingChild(): void {
        $this->expectException(NotFound::class);
        $this->makeNode()->getChild('missing.txt');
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
