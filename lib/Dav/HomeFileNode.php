<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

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
 * @api Instantiated by the DAV tree, not by the DI container.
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
        $this->assertReadableEncryption();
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
     * @throws UnsupportedEncryptedContent When per-user encryption prevents metadata reads
     */
    #[\Override]
    public function getSize(): int {
        $this->assertReadableEncryption();
        return (int)$this->file->getSize();
    }

    /**
     * Returns the Nextcloud entity tag.
     *
     * @return string Entity tag supplied by the file cache
     * @throws UnsupportedEncryptedContent When per-user encryption prevents metadata reads
     */
    #[\Override]
    public function getETag(): string {
        $this->assertReadableEncryption();
        return $this->file->getEtag();
    }

    /**
     * Returns the Nextcloud MIME type.
     *
     * @return string MIME type supplied by the file cache
     * @throws UnsupportedEncryptedContent When per-user encryption prevents metadata reads
     */
    #[\Override]
    public function getContentType(): string {
        $this->assertReadableEncryption();
        return $this->file->getMimeType();
    }

    /**
     * Returns the file modification time from the Nextcloud file cache.
     *
     * @return int Unix timestamp of the last file modification
     * @throws UnsupportedEncryptedContent When per-user encryption prevents metadata reads
     */
    #[\Override]
    public function getLastModified(): int {
        $this->assertReadableEncryption();
        return $this->file->getMTime();
    }

    /**
     * Refuses metadata and content reads when encryption policy forbids them.
     *
     * @throws UnsupportedEncryptedContent When per-user encryption prevents reads
     */
    private function assertReadableEncryption(): void {
        if ($this->file->isEncrypted() && !$this->canDecrypt()) {
            throw new UnsupportedEncryptedContent();
        }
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
