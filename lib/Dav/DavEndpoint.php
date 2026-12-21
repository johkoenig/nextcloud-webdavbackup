<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Dav;

use OCA\WebdavBackup\AppInfo\Application;
use OCA\WebdavBackup\Auth\BasicAuthParser;
use OCA\WebdavBackup\Auth\BackupAccountAuth;
use Sabre\HTTP\Response as SabreResponse;

/**
 * Handles one WebDAV request for the backup endpoint: credential
 * verification followed by Sabre server invocation.
 *
 * The endpoint is reached through Nextcloud's remote.php entry point, which
 * bootstraps the server but never runs the core login handling. Basic Auth
 * credentials that are not Nextcloud user credentials would otherwise be
 * rejected with a 401 before routing (see #23). All request data is passed
 * in explicitly so the class stays unit-testable.
 *
 * @psalm-api Instantiated by the DAV entry point and its tests.
 */
final class DavEndpoint {
    /**
     * Request headers forwarded to the Sabre request.
     */
    private const FORWARDED_HEADERS = ['Content-Type', 'Depth', 'Brief', 'Range', 'If-Match', 'If-None-Match', 'Lock-Token', 'Timeout'];
    private const WRITE_METHODS = ['PUT', 'DELETE', 'MKCOL', 'PROPPATCH', 'COPY', 'MOVE', 'LOCK', 'UNLOCK'];

    public function __construct(
        private readonly BasicAuthParser $parser,
        private readonly BackupAccountAuth $auth,
        private readonly DavServerFactory $factory,
        private readonly DavInvoker $invoker,
    ) {
    }

    /**
     * @param array<string, string> $headers incoming request headers
     * @param resource|string|null $body raw request body
     */
    public function handle(
        string $authorizationHeader,
        string $method,
        string $path,
        array $headers,
        $body,
        string $baseUri,
    ): SabreResponse {
        $credentials = $this->parser->parse($authorizationHeader);
        if ($credentials === null || !$this->auth->verify($credentials)) {
            $response = new SabreResponse(401);
            $response->setHeader('WWW-Authenticate', 'Basic realm="' . Application::APP_ID . '", charset="UTF-8"');
            return $response;
        }

        if (in_array(strtoupper($method), self::WRITE_METHODS, true)) {
            return new SabreResponse(403);
        }

        if (strtoupper($method) === 'OPTIONS') {
            $response = new SabreResponse(200);
            $response->setHeader('Allow', 'OPTIONS, GET, HEAD, PROPFIND');
            $response->setHeader('DAV', '1');
            $response->setHeader('MS-Author-Via', 'DAV');
            $response->setHeader('Accept-Ranges', 'bytes');
            $response->setHeader('Content-Length', '0');
            return $response;
        }

        $normalizedPath = str_replace('\\', '/', rawurldecode($path));
        if (in_array('..', explode('/', $normalizedPath), true)) {
            return new SabreResponse(404);
        }

        $server = $this->factory->create(
            $method,
            $path,
            $this->forwardedHeaders($headers),
            $body,
            $baseUri,
        );
        return $this->invoker->invoke($server);
    }

    /**
     * @param array<string, string> $headers
     * @return array<string, string>
     */
    private function forwardedHeaders(array $headers): array {
        $forwarded = [];
        foreach (self::FORWARDED_HEADERS as $name) {
            foreach ($headers as $headerName => $value) {
                if (strcasecmp($headerName, $name) === 0 && $value !== '') {
                    $forwarded[$name] = $value;
                    break;
                }
            }
        }
        return $forwarded;
    }
}
