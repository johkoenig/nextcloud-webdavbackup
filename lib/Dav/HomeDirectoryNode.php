<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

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
 * are implemented here.
 *
 * @psalm-api Instantiated by the DAV tree, not by the DI container.
 */
final class HomeDirectoryNode extends DAV\Collection {
    public function __construct(
        private readonly Folder $folder,
        private readonly string $displayName,
        private readonly IAppConfig $config,
    ) {
    }

    #[\Override]
    public function getName(): string {
        return $this->displayName;
    }

    #[\Override]
    public function getChildren(): array {
        $children = [];
        foreach ($this->folder->getDirectoryListing() as $node) {
            $children[] = $this->wrapNode($node);
        }
        return $children;
    }

    #[\Override]
    public function getLastModified(): int {
        return $this->folder->getMTime();
    }

    private function wrapNode(Node $node): DAV\INode {
        $name = $node->getName();
        if ($node instanceof Folder) {
            return new HomeDirectoryNode($node, $name, $this->config);
        }
        if ($node instanceof File) {
            return new HomeFileNode($node, $this->config);
        }
        throw new DAV\Exception\Forbidden('Unsupported node type: ' . $name);
    }
}
