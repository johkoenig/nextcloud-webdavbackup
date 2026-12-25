<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Manifest;

/**
 * Raised when a manifest payload cannot be encoded as JSON.
 */
final class ManifestEncodingException extends \RuntimeException {
    /**
     * Creates the domain encoding failure with its JSON cause preserved.
     *
     * @param \JsonException $previous JSON encoder failure that triggered this exception
     */
    public function __construct(\JsonException $previous) {
        parent::__construct('Could not encode manifest JSON', 0, $previous);
    }
}
