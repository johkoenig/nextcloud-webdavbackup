<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Auth;

/**
 * Parses HTTP Basic Auth Authorization headers.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class BasicAuthParser {
    /** Case-sensitive Basic scheme prefix required by the authentication contract. */
    private const SCHEME_PREFIX = 'Basic ';

    /**
     * Parses a Basic Authorization header without reconstructing credential delimiters.
     *
     * @param string $authorizationHeader Raw header supplied by the HTTP boundary
     * @return BasicCredentials|null Parsed handle and password, or null for malformed input
     */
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
