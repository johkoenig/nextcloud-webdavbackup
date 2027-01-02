<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Tests\Unit\Dav;

use OCA\WebdavBackup\Dav\CaseInsensitiveNameCollision;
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

        return new HomeDirectoryNode($folder, 'data', $this->createStub(IAppConfig::class), 'files/testuser1/data');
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

    /**
     * Builds a directory node whose folder lists the supplied child folder names.
     *
     * @param list<string> $childNames Synthetic child folder names
     * @return HomeDirectoryNode Directory node backed by a folder stub listing the given child folders
     */
    private function makeCollidingNode(array $childNames): HomeDirectoryNode {
        $children = [];
        foreach ($childNames as $name) {
            $child = $this->createStub(Folder::class);
            $child->method('getName')->willReturn($name);
            $children[] = $child;
        }
        $folder = $this->createStub(Folder::class);
        $folder->method('getDirectoryListing')->willReturn($children);
        return new HomeDirectoryNode($folder, 'data', $this->createStub(IAppConfig::class), 'files/testuser1/data');
    }

    public function testGetChildrenFailsClosedOnCaseInsensitiveFolderCollision(): void {
        $node = $this->makeCollidingNode(['Documents', 'documents']);

        try {
            $node->getChildren();
            self::fail('Expected the case-insensitive collision to fail closed');
        } catch (CaseInsensitiveNameCollision $exception) {
            self::assertSame(403, $exception->getHTTPCode());
            self::assertStringContainsString('Case-insensitive name collision detected', $exception->getMessage());
            self::assertStringContainsString('files/testuser1/data/Documents/', $exception->getMessage());
            self::assertStringContainsString('files/testuser1/data/documents/', $exception->getMessage());
        }
    }

    public function testGetChildrenFailsClosedOnCaseInsensitiveFileCollisionWithoutTrailingSlash(): void {
        $first = $this->createStub(File::class);
        $first->method('getName')->willReturn('Readme.txt');
        $second = $this->createStub(File::class);
        $second->method('getName')->willReturn('README.TXT');
        $folder = $this->createStub(Folder::class);
        $folder->method('getDirectoryListing')->willReturn([$first, $second]);
        $node = new HomeDirectoryNode($folder, 'data', $this->createStub(IAppConfig::class), 'files/testuser1/data');

        $this->expectException(CaseInsensitiveNameCollision::class);
        $this->expectExceptionMessage('files/testuser1/data/Readme.txt');
        $this->expectExceptionMessage('files/testuser1/data/README.TXT');
        $node->getChildren();
    }

    public function testNestedCollisionNamesTheFullNestedPath(): void {
        $grandchildA = $this->createStub(Folder::class);
        $grandchildA->method('getName')->willReturn('Documents');
        $grandchildB = $this->createStub(Folder::class);
        $grandchildB->method('getName')->willReturn('documents');
        $subFolder = $this->createStub(Folder::class);
        $subFolder->method('getName')->willReturn('Sub');
        $subFolder->method('getDirectoryListing')->willReturn([$grandchildA, $grandchildB]);

        $folder = $this->createStub(Folder::class);
        $folder->method('getDirectoryListing')->willReturn([$subFolder]);
        $node = new HomeDirectoryNode($folder, 'data', $this->createStub(IAppConfig::class), 'files/testuser1/data');

        $children = $node->getChildren();
        self::assertCount(1, $children);
        $this->expectException(CaseInsensitiveNameCollision::class);
        $this->expectExceptionMessage('files/testuser1/data/Sub/Documents/');
        $this->expectExceptionMessage('files/testuser1/data/Sub/documents/');
        $children[0]->getChildren();
    }

    public function testUnicodeCaseFoldingIsDetected(): void {
        $node = $this->makeCollidingNode(['Ärger', 'ärger']);

        $this->expectException(CaseInsensitiveNameCollision::class);
        $node->getChildren();
    }

    public function testDistinctNamesDoNotCollide(): void {
        $node = $this->makeCollidingNode(['Documents', 'documents-archive', 'DOCUMENTS2']);
        self::assertCount(3, $node->getChildren());
    }
}
