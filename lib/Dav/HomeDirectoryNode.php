<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Dav;

use OCP\Files\File;
use OCP\Files\Folder;
use OCP\Files\Node;
use OCP\IAppConfig;
use Sabre\DAV;

/**
 * Read-only Sabre collection backed by a Nextcloud folder node.
 *
 * Write access is refused by the Sabre base classes (createFile,
 * createDirectory, delete and setName throw Forbidden); only read methods
 * are implemented here. Building the children fails closed when two child
 * names collide on case-insensitive filesystems (ADR-0012).
 *
 * @api Instantiated by the DAV tree, not by the DI container.
 */
final class HomeDirectoryNode extends DAV\Collection {
    /**
     * Creates a read-only directory adapter for one Nextcloud folder.
     *
     * @param Folder $folder Nextcloud folder supplying children and metadata
     * @param string $displayName DAV collection name shown to backup clients
     * @param IAppConfig $config Nextcloud configuration passed to child file nodes
     * @param string $path DAV path of this collection relative to the backup root, without trailing slash
     */
    public function __construct(
        private readonly Folder $folder,
        private readonly string $displayName,
        private readonly IAppConfig $config,
        private readonly string $path,
    ) {
    }

    /**
     * Returns the configured DAV display name.
     *
     * @return string Collection name shown to backup clients
     */
    #[\Override]
    public function getName(): string {
        return $this->displayName;
    }

    /**
     * Wraps every Nextcloud child node in its read-only DAV adapter.
     *
     * @return list<DAV\INode> DAV nodes for all files and folders below this collection
     * @throws CaseInsensitiveNameCollision When two child names collide on case-insensitive filesystems
     */
    #[\Override]
    public function getChildren(): array {
        $listing = $this->folder->getDirectoryListing();
        $entries = [];
        foreach ($listing as $node) {
            $entries[] = ['name' => $node->getName(), 'collection' => $node instanceof Folder];
        }
        CaseCollisionGuard::assertNoCollisions($entries, $this->path);
        $children = [];
        foreach ($listing as $node) {
            $children[] = $this->wrapNode($node);
        }
        return $children;
    }

    /**
     * Returns the folder modification time from the Nextcloud file cache.
     *
     * @return int Unix timestamp of the last folder modification
     */
    #[\Override]
    public function getLastModified(): int {
        return $this->folder->getMTime();
    }

    /**
     * Converts one Nextcloud node into the matching read-only DAV node.
     *
     * @param Node $node Nextcloud file or folder to adapt
     * @return DAV\INode Read-only DAV file or collection adapter
     * @throws DAV\Exception\Forbidden When the Nextcloud node type is unsupported
     */
    private function wrapNode(Node $node): DAV\INode {
        $name = $node->getName();
        if ($node instanceof Folder) {
            return new HomeDirectoryNode($node, $name, $this->config, $this->path . '/' . $name);
        }
        if ($node instanceof File) {
            return new HomeFileNode($node, $this->config);
        }
        throw new DAV\Exception\Forbidden('Unsupported node type: ' . $name);
    }
}
