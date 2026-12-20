<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Auth;

/**
 * Parses HTTP Basic Auth Authorization headers.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class BasicAuthParser {
    private const SCHEME_PREFIX = 'Basic ';

    public function parse(string $authorizationHeader): ?BasicCredentials {
        if (!str_starts_with($authorizationHeader, self::SCHEME_PREFIX)) {
            return null;
        }
        $decoded = base64_decode(substr($authorizationHeader, strlen(self::SCHEME_PREFIX)), true);
        if ($decoded === false) {
            return null;
        }
        $parts = explode(':', $decoded, 2);
        if (count($parts) !== 2 || $parts[0] === '') {
            return null;
        }
        return new BasicCredentials($parts[0], $parts[1]);
    }
}
