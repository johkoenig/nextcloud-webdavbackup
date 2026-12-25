<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Dav;

use OCP\Files\File;
use OCP\IAppConfig;
use Sabre\DAV;

/**
 * Read-only Sabre file node backed by a Nextcloud file node.
 *
 * Write access is refused by the Sabre base classes (put, delete and
 * setName throw Forbidden); only read methods are implemented here.
 *
 * @psalm-api Instantiated by the DAV tree, not by the DI container.
 */
final class HomeFileNode extends DAV\File {
    /**
     * Creates a read-only adapter for one Nextcloud file.
     *
     * @param File $file Nextcloud file supplying content and metadata
     * @param IAppConfig $config Nextcloud configuration used for the encryption check
     */
    public function __construct(
        private readonly File $file,
        private readonly IAppConfig $config,
    ) {
    }

    /**
     * Returns the Nextcloud file name.
     *
     * @return string File name shown in the DAV collection
     */
    #[\Override]
    public function getName(): string {
        return $this->file->getName();
    }

    /**
     * Opens the plaintext file stream or refuses unsupported encryption.
     *
     * @return resource Read-only PHP stream for the Nextcloud file content
     * @throws UnsupportedEncryptedContent When per-user encryption prevents plaintext reads
     * @throws FileContentUnavailable When Nextcloud cannot open the file stream
     */
    #[\Override]
    public function get() {
        if ($this->file->isEncrypted() && !$this->canDecrypt()) {
            throw new UnsupportedEncryptedContent();
        }
        $stream = $this->file->fopen('r');
        if (!is_resource($stream)) {
            throw new FileContentUnavailable();
        }
        return $stream;
    }

    /**
     * Returns the file size from the Nextcloud file cache.
     *
     * @return int File size in bytes
     */
    #[\Override]
    public function getSize(): int {
        return (int)$this->file->getSize();
    }

    /**
     * Returns the Nextcloud entity tag when one is available.
     *
     * @return string|null Entity tag or null when the file cache has none
     */
    #[\Override]
    public function getETag(): ?string {
        return $this->file->getEtag();
    }

    /**
     * Returns the Nextcloud MIME type when one is available.
     *
     * @return string|null MIME type or null when the file cache has none
     */
    #[\Override]
    public function getContentType(): ?string {
        return $this->file->getMimeType();
    }

    /**
     * Returns the file modification time from the Nextcloud file cache.
     *
     * @return int Unix timestamp of the last file modification
     */
    #[\Override]
    public function getLastModified(): int {
        return $this->file->getMTime();
    }

    /**
     * Returns whether the current encryption mode permits plaintext reads.
     *
     * @return bool True when server encryption and master-key decryption are both enabled
     */
    private function canDecrypt(): bool {
        return $this->config->getValueBool('core', 'encryption_enabled')
            && $this->config->getValueBool('encryption', 'useMasterKey', false);
    }
}
