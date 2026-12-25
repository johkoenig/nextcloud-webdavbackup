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
    public function __construct(
        public readonly string $handle,
        public readonly string $password,
    ) {
    }
}
