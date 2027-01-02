<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Dav;

use OCA\WebdavBackup\Manifest\ManifestGenerator;
use OCP\Files\Folder;
use OCP\IAppConfig;
use Sabre\DAV;

/**
 * Exposes one user home as native data below `data` plus a sibling manifest.
 */
final class UserHomeCollection extends DAV\Collection {
    /**
     * Domain generator shared with the parent collection for consistent timestamps.
     *
     * @var ManifestGenerator
     */
    private readonly ManifestGenerator $manifestGenerator;

    /**
     * Creates one user-home collection and its default manifest generator.
     *
     * @param Folder $folder Nextcloud home folder exposed as native backup content
     * @param string $displayName Nextcloud user ID used as the DAV collection name
     * @param IAppConfig $config Nextcloud configuration used by default collaborators
     * @param string $path DAV path of this collection relative to the backup root, without trailing slash
     * @param ManifestGenerator|null $manifestGenerator Optional shared generator for consistent timestamps
     */
    public function __construct(
        private readonly Folder $folder,
        private readonly string $displayName,
        private readonly IAppConfig $config,
        private readonly string $path,
        ?ManifestGenerator $manifestGenerator = null,
    ) {
        $this->manifestGenerator = $manifestGenerator ?? new ManifestGenerator($config);
    }

    /**
     * Returns the user ID used as the DAV collection name.
     *
     * @return string Nextcloud user ID shown to backup clients
     */
    #[\Override]
    public function getName(): string {
        return $this->displayName;
    }

    /**
     * Builds the native data collection and its sibling user manifest.
     *
     * @return list{HomeDirectoryNode, ManifestNode} Native data collection followed by the user manifest
     * @throws \Sabre\DAV\Exception\Forbidden When the user manifest cannot be encoded
     * @throws UnsupportedEncryptedContent When per-user encryption makes metadata unsafe
     */
    #[\Override]
    public function getChildren(): array {
        $manifest = new ManifestNode(
            fn (): string => ManifestErrorTranslator::user($this->manifestGenerator, $this->displayName, $this->folder),
            $this->manifestGenerator->getLastModified(),
        );
        return [
            new HomeDirectoryNode($this->folder, 'data', $this->config, $this->path . '/data'),
            $manifest,
        ];
    }

    /**
     * Returns the home folder modification time from the Nextcloud file cache.
     *
     * @return int Unix timestamp of the last home-folder modification
     */
    #[\Override]
    public function getLastModified(): int {
        return $this->folder->getMTime();
    }
}
