<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Dav;

use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IUserManager;
use Sabre\DAV;

/**
 * Root collection of the app-centric backup DAV tree.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class BackupRootCollection extends DAV\Collection {
    private readonly ManifestGenerator $manifestGenerator;

    public function __construct(
        private readonly IAppConfig $config,
        private readonly IRootFolder $rootFolder,
        private readonly IUserManager $userManager,
    ) {
        $this->manifestGenerator = new ManifestGenerator($config);
    }

    #[\Override]
    public function getName(): string {
        return 'webdavbackup';
    }

    #[\Override]
    public function getChildren(): array {
        $manifest = new ManifestNode(
            fn (): string => $this->manifestGenerator->generateGlobal(['files']),
            $this->manifestGenerator->getLastModified(),
        );
        return [
            $manifest,
            new FilesAppCollection($this->config, $this->rootFolder, $this->userManager, $this->manifestGenerator),
        ];
    }
}
