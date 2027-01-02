<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Dav;

use OCA\WebdavBackup\AppId;
use OCA\WebdavBackup\Manifest\ManifestGenerator;
use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IUserManager;
use Sabre\DAV;

/**
 * Root collection of the app-centric backup DAV tree.
 *
 * @api Instantiated by the Nextcloud DI container.
 */
final class BackupRootCollection extends DAV\Collection {
    /**
     * Domain generator shared with the files child collection.
     *
     * @var ManifestGenerator
     */
    private readonly ManifestGenerator $manifestGenerator;

    /**
     * Creates the root collection and its timestamp-consistent generator.
     *
     * @param IAppConfig $config Nextcloud configuration used by the manifest generator
     * @param IRootFolder $rootFolder Nextcloud root folder passed to the files collection
     * @param IUserManager $userManager Nextcloud user manager passed to the files collection
     */
    public function __construct(
        private readonly IAppConfig $config,
        private readonly IRootFolder $rootFolder,
        private readonly IUserManager $userManager,
    ) {
        $this->manifestGenerator = new ManifestGenerator($config);
    }

    /**
     * Returns the root collection name used in DAV hrefs.
     *
     * @return string Shared Nextcloud application ID
     */
    #[\Override]
    public function getName(): string {
        return AppId::VALUE;
    }

    /**
     * Builds the global manifest and the files application collection.
     *
     * @return list{ManifestNode, FilesAppCollection} Global manifest followed by the files application
     * @throws \Sabre\DAV\Exception\Forbidden When the global manifest cannot be encoded
     */
    #[\Override]
    public function getChildren(): array {
        $manifest = new ManifestNode(
            fn (): string => ManifestErrorTranslator::global($this->manifestGenerator, ['files']),
            $this->manifestGenerator->getLastModified(),
        );
        return [
            $manifest,
            new FilesAppCollection($this->config, $this->rootFolder, $this->userManager, FilesAppCollection::NAME, $this->manifestGenerator),
        ];
    }
}
