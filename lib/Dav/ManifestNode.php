<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Dav;

use Sabre\DAV;
use Sabre\DAV\Exception\Forbidden;

final class ManifestNode extends DAV\File {
    private ?string $payload = null;

    /** @var \Closure(): string */
    private readonly \Closure $payloadFactory;

    /**
     * @param \Closure(): string $payloadFactory
     */
    public function __construct(
        \Closure $payloadFactory,
        private readonly int $lastModified,
    ) {
        $this->payloadFactory = $payloadFactory;
    }

    #[\Override]
    public function getName(): string {
        return 'manifest.json';
    }

    #[\Override]
    public function get() {
        $payload = $this->payload();
        $stream = fopen('php://temp/maxmemory:2097152', 'r+');
        if (!is_resource($stream)) {
            throw new Forbidden('Could not open manifest stream');
        }
        $length = strlen($payload);
        $offset = 0;
        while ($offset < $length) {
            $written = fwrite($stream, substr($payload, $offset, 1048576));
            if ($written === false || $written === 0) {
                fclose($stream);
                throw new Forbidden('Could not write manifest stream');
            }
            $offset += $written;
        }
        rewind($stream);
        return $stream;
    }

    #[\Override]
    public function getSize(): int {
        return strlen($this->payload());
    }

    #[\Override]
    public function getETag(): ?string {
        return hash('sha256', $this->payload());
    }

    #[\Override]
    public function getContentType(): ?string {
        return 'application/json';
    }

    #[\Override]
    public function getLastModified(): int {
        return $this->lastModified;
    }

    private function payload(): string {
        if ($this->payload === null) {
            $this->payload = ($this->payloadFactory)();
        }
        return $this->payload;
    }
}
