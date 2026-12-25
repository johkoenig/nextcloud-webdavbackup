<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Routing;

/**
 * Routes a request path below the remote service root.
 *
 * The remote service is registered at /remote.php/webdavbackup/ (ADR-0001).
 * The DAV tree lives below the /dav/ prefix; every other path below the
 * service root is reserved for future non-DAV endpoints (status.php, health
 * check, version info) and is answered with 404 for now (issue #84,
 * ADR-0010). The split is made on the raw, undecoded request path so reserved
 * delimiters and Unicode names reach Sabre unchanged; encoded lookalikes of
 * the /dav/ segment therefore do not match and fail closed with 404.
 *
 * @psalm-api Instantiated by the DAV entry point (appinfo/v1/dav.php) and its
 * tests.
 */
final class ServiceRouter {
    /**
     * Path segment below the service root that prefixes the DAV tree.
     */
    public const string DAV_SEGMENT = 'dav';

    /**
     * Maps a raw request path onto the DAV endpoint or the 404 placeholder.
     *
     * @param string $rawPath raw request path without the query string
     * @param string $baseUri service base URI as provided by remote.php
     * @return array{kind: 'dav', path: string, baseUri: string}|array{kind: 'not-found'}
     *         'dav' carries the DAV path relative to the prefixed base URI and
     *         the prefixed base URI itself; 'not-found' marks every path that
     *         is outside the service root or below the reserved root without
     *         the /dav/ prefix.
     */
    public function route(string $rawPath, string $baseUri): array {
        $basePath = rtrim($baseUri, '/');
        if ($rawPath !== $basePath && !str_starts_with($rawPath, $basePath . '/')) {
            return ['kind' => 'not-found'];
        }
        $remainder = substr($rawPath, strlen($basePath));
        if ($remainder === '') {
            return ['kind' => 'not-found'];
        }
        $prefix = '/' . self::DAV_SEGMENT;
        if ($remainder !== $prefix && !str_starts_with($remainder, $prefix . '/')) {
            return ['kind' => 'not-found'];
        }
        $davPath = substr($remainder, strlen($prefix));
        return [
            'kind' => 'dav',
            'path' => $davPath === '' ? '/' : $davPath,
            'baseUri' => $basePath . $prefix . '/',
        ];
    }
}
