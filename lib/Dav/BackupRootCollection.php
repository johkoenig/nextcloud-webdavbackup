<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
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
    public function __construct(
        private readonly IAppConfig $config,
        private readonly IRootFolder $rootFolder,
        private readonly IUserManager $userManager,
    ) {
    }

    #[\Override]
    public function getName(): string {
        return 'webdavbackup';
    }

    #[\Override]
    public function getChildren(): array {
        return [new FilesAppCollection($this->config, $this->rootFolder, $this->userManager)];
    }
}
