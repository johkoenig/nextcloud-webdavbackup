<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Dav;

use OCA\WebdavBackup\AppId;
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
    /** Read methods forwarded to Sabre; every other method is refused with 403. */
    private const READ_METHODS = ['GET', 'HEAD', 'PROPFIND'];

    /**
     * Creates the endpoint with its authentication and Sabre collaborators.
     *
     * @param BasicAuthParser $parser Parser for the raw Basic Authorization header
     * @param BackupAccountAuth $auth Credential verifier for configured backup accounts
     * @param DavServerFactory $factory Factory for the request-specific Sabre server
     * @param DavInvoker $invoker Trust boundary that converts DAV outcomes into responses
     */
    public function __construct(
        private readonly BasicAuthParser $parser,
        private readonly BackupAccountAuth $auth,
        private readonly DavServerFactory $factory,
        private readonly DavInvoker $invoker,
    ) {
    }

    /**
     * Authenticates one request, enforces read-only methods, and invokes Sabre.
     *
     * @param string $authorizationHeader Raw Authorization header supplied by the HTTP boundary
     * @param string $method HTTP method used for the read-only allowlist
     * @param string $path Raw request path forwarded without reserved-delimiter reconstruction
     * @param array<string, string> $headers Incoming request headers keyed by field name
     * @param resource|string|null $body Raw request body stream, string, or null for no body
     * @param string $baseUri Base URI assigned by Nextcloud's remote.php entry point
     * @return SabreResponse Authentication, method, routing, or DAV response for this request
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
            $response->setHeader('WWW-Authenticate', 'Basic realm="' . AppId::VALUE . '", charset="UTF-8"');
            return $response;
        }

        $upperMethod = strtoupper($method);

        if ($upperMethod === 'OPTIONS') {
            $response = new SabreResponse(200);
            $response->setHeader('Allow', 'OPTIONS, GET, HEAD, PROPFIND');
            $response->setHeader('DAV', '1');
            $response->setHeader('MS-Author-Via', 'DAV');
            $response->setHeader('Accept-Ranges', 'bytes');
            $response->setHeader('Content-Length', '0');
            return $response;
        }

        if (!in_array($upperMethod, self::READ_METHODS, true)) {
            return new SabreResponse(403);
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
     * Selects supported non-empty headers using case-insensitive field names.
     *
     * @param array<string, string> $headers Incoming headers keyed by their original field names
     * @return array<string, string> Allowlisted headers keyed by their canonical Sabre names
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
