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
    public function __construct(
        private readonly File $file,
        private readonly IAppConfig $config,
    ) {
    }

    #[\Override]
    public function getName(): string {
        return $this->file->getName();
    }

    #[\Override]
    public function get() {
        if ($this->file->isEncrypted() && !$this->canDecrypt()) {
            throw new UnsupportedEncryptedContent();
        }
        return $this->file->fopen('r');
    }

    private function canDecrypt(): bool {
        return $this->config->getValueBool('core', 'encryption_enabled')
            && $this->config->getValueBool('encryption', 'useMasterKey', false);
    }

    #[\Override]
    public function getSize(): int {
        return (int)$this->file->getSize();
    }

    #[\Override]
    public function getETag(): ?string {
        return $this->file->getEtag();
    }

    #[\Override]
    public function getContentType(): ?string {
        return $this->file->getMimeType();
    }

    #[\Override]
    public function getLastModified(): int {
        return $this->file->getMTime();
    }
}
