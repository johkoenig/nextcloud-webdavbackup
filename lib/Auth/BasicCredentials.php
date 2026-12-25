<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Auth;

/**
 * Parsed Basic Auth credentials (handle and password).
 *
 * @psalm-api Used by the DAV controller and its tests.
 */
final class BasicCredentials {
    /**
     * Creates an immutable credential pair for the authentication boundary.
     *
     * @param string $handle Backup handle decoded from the Basic Auth user field
     * @param string $password Plaintext password used only for immediate hash verification
     */
    public function __construct(
        public readonly string $handle,
        public readonly string $password,
    ) {
    }
}
