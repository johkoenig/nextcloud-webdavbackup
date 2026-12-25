<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Dav;

use Sabre\DAV\Server as SabreServer;
use Sabre\HTTP\Request as SabreRequest;

/**
 * Builds the standalone Sabre server for the backup endpoint.
 *
 * The Sabre request is constructed explicitly from the Nextcloud request
 * data instead of the SAPI globals, so the endpoint behaves identically
 * behind index.php and pretty URLs and stays unit-testable.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class DavServerFactory {
    public function __construct(
        private readonly BackupRootCollection $rootCollection,
    ) {
    }

    /**
     * @param array<string, string> $headers
     * @param resource|string|null $body
     */
    public function create(string $method, string $path, array $headers, $body, string $baseUri): SabreServer {
        $server = new SabreServer($this->rootCollection, new NullSapi());
        $server->setBaseUri($baseUri);

        $url = rtrim($baseUri, '/') . '/' . ltrim($path, '/');
        $request = new SabreRequest($method, $url, $headers, $body);
        $request->setBaseUrl($baseUri);
        $server->httpRequest = $request;

        return $server;
    }
}
