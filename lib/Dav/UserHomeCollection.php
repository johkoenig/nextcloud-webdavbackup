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
    private readonly ManifestGenerator $manifestGenerator;

    public function __construct(
        private readonly Folder $folder,
        private readonly string $displayName,
        private readonly IAppConfig $config,
        ?ManifestGenerator $manifestGenerator = null,
    ) {
        $this->manifestGenerator = $manifestGenerator ?? new ManifestGenerator($config);
    }

    #[\Override]
    public function getName(): string {
        return $this->displayName;
    }

    #[\Override]
    public function getChildren(): array {
        $manifest = new ManifestNode(
            fn (): string => $this->manifestGenerator->generateUser($this->displayName, $this->folder),
            $this->manifestGenerator->getLastModified(),
        );
        return [
            new HomeDirectoryNode($this->folder, 'data', $this->config),
            $manifest,
        ];
    }

    #[\Override]
    public function getLastModified(): int {
        return $this->folder->getMTime();
    }
}
