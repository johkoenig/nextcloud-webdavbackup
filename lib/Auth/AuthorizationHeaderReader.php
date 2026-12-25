<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Auth;

/**
 * Reads the HTTP Authorization header from every server variable that can
 * carry it.
 *
 * The endpoint runs through Nextcloud's remote.php entry point, which does
 * not pass the header through the app framework request. Depending on the
 * web server SAPI and rewrite state the header arrives in different
 * $_SERVER keys; this reader checks all of them in order of preference.
 *
 * @psalm-api Instantiated by the DAV entry point and its tests.
 */
final class AuthorizationHeaderReader {
    /**
     * Server variables that may hold the raw Authorization header value.
     * REDIRECT_HTTP_AUTHORIZATION appears when Apache mod_rewrite caused an
     * internal redirect after the header was captured.
     */
    private const HEADER_KEYS = [
        'HTTP_AUTHORIZATION',
        'REDIRECT_HTTP_AUTHORIZATION',
    ];

    /**
     * Returns the first available Authorization value or a PHP Auth Basic fallback.
     *
     * @return string Raw Authorization header, or an empty string when no credentials exist
     */
    public function read(): string {
        foreach (self::HEADER_KEYS as $key) {
            $value = $_SERVER[$key] ?? null;
            if (is_string($value) && $value !== '') {
                return $value;
            }
        }
        $user = $_SERVER['PHP_AUTH_USER'] ?? null;
        if (is_string($user) && $user !== '') {
            $password = $_SERVER['PHP_AUTH_PW'] ?? null;
            return 'Basic ' . base64_encode($user . ':' . (is_string($password) ? $password : ''));
        }
        return '';
    }
}
