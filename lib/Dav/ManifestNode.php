<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Dav;

use Sabre\DAV;
use Sabre\DAV\Exception\Forbidden;

/**
 * Serves one generated manifest through a memoized, bounded temporary stream.
 *
 * The payload factory is evaluated at most once per node instance so DAV
 * headers and body describe the same bytes (ADR-0009).
 */
final class ManifestNode extends DAV\File {
    /**
     * Memoized manifest JSON, initialized on the first payload read.
     *
     * @var string|null
     */
    private ?string $payload = null;

    /**
     * Factory that generates the manifest JSON on demand.
     *
     * @var \Closure(): string
     */
    private readonly \Closure $payloadFactory;

    /**
     * Creates a manifest node with one payload factory and modification time.
     *
     * @param \Closure(): string $payloadFactory Factory returning the manifest JSON payload
     * @param int $lastModified Unix timestamp exposed through DAV metadata
     */
    public function __construct(
        \Closure $payloadFactory,
        private readonly int $lastModified,
    ) {
        $this->payloadFactory = $payloadFactory;
    }

    /**
     * Returns the fixed manifest file name.
     *
     * @return string Manifest file name `manifest.json`
     */
    #[\Override]
    public function getName(): string {
        return 'manifest.json';
    }

    /**
     * Streams the memoized manifest in bounded chunks through a temporary stream.
     *
     * @return resource Read-only PHP stream containing the complete manifest JSON
     * @throws Forbidden When the temporary stream cannot be opened or written completely
     */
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

    /**
     * Returns the exact byte length of the memoized manifest.
     *
     * @return int Manifest payload size in bytes
     */
    #[\Override]
    public function getSize(): int {
        return strlen($this->payload());
    }

    /**
     * Returns the SHA-256 entity tag of the memoized manifest.
     *
     * @return string|null Hex-encoded SHA-256 hash of the manifest payload
     */
    #[\Override]
    public function getETag(): ?string {
        return hash('sha256', $this->payload());
    }

    /**
     * Returns the manifest media type.
     *
     * @return string|null JSON media type for the manifest payload
     */
    #[\Override]
    public function getContentType(): ?string {
        return 'application/json';
    }

    /**
     * Returns the modification time supplied by the manifest generator.
     *
     * @return int Unix timestamp shared with the generated payload
     */
    #[\Override]
    public function getLastModified(): int {
        return $this->lastModified;
    }

    /**
     * Returns the memoized payload and initializes it on the first call.
     *
     * @return string Complete manifest JSON used by headers and body
     * @throws Forbidden When the payload factory cannot encode the manifest
     * @throws UnsupportedEncryptedContent When the payload factory refuses unsafe encryption metadata
     */
    private function payload(): string {
        if ($this->payload === null) {
            $this->payload = ($this->payloadFactory)();
        }
        return $this->payload;
    }
}
