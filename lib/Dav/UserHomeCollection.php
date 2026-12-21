<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Dav;

use OCP\Files\Folder;
use OCP\IAppConfig;
use Sabre\DAV;

final class UserHomeCollection extends DAV\Collection {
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
        return [new HomeDirectoryNode($this->folder, 'data', $this->config)];
    }

    #[\Override]
    public function getLastModified(): int {
        return $this->folder->getMTime();
    }
}
