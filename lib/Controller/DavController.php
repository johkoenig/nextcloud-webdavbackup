<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Controller;

use OCA\WebdavBackup\AppInfo\Application;
use OCA\WebdavBackup\Auth\BasicAuthParser;
use OCA\WebdavBackup\Auth\BackupAccountAuth;
use OCA\WebdavBackup\Dav\DavInvoker;
use OCA\WebdavBackup\Dav\DavResponse;
use OCA\WebdavBackup\Dav\DavServerFactory;
use OCP\AppFramework\Controller;
use OCP\AppFramework\Http;
use OCP\AppFramework\Http\Attribute\NoCSRFRequired;
use OCP\AppFramework\Http\Attribute\PublicPage;
use OCP\AppFramework\Http\Response;
use OCP\IRequest;

/**
 * Own WebDAV endpoint at /apps/webdavbackup/dav/.
 *
 * Spike stage: Basic Auth against the app config and a read-only tree of
 * the configured foreign user homes. Public page: backup accounts are not
 * logged-in users, so no session and no CSRF check apply.
 *
 * @psalm-api Instantiated by the Nextcloud app framework by route convention.
 */
final class DavController extends Controller {
    /** Request headers forwarded to the Sabre request. */
    private const FORWARDED_HEADERS = ['Content-Type', 'Depth', 'Brief', 'Range', 'If-Match', 'If-None-Match', 'Lock-Token', 'Timeout'];

    public function __construct(
        string $appName,
        IRequest $request,
        private readonly BasicAuthParser $parser,
        private readonly BackupAccountAuth $auth,
        private readonly DavServerFactory $factory,
        private readonly DavInvoker $invoker,
    ) {
        parent::__construct($appName, $request);
    }

    #[PublicPage]
    #[NoCSRFRequired]
    public function handle(string $path = ''): Response {
        $credentials = $this->parser->parse($this->authorizationHeader());
        if ($credentials === null || !$this->auth->verify($credentials)) {
            $response = new Response();
            $response->setStatus(Http::STATUS_UNAUTHORIZED);
            $response->addHeader('WWW-Authenticate', 'Basic realm="' . Application::APP_ID . '", charset="UTF-8"');
            return $response;
        }

        $body = fopen('php://input', 'r');
        $server = $this->factory->create(
            $this->request->getMethod(),
            $path,
            $this->forwardedHeaders(),
            $body === false ? null : $body,
            $this->baseUri(),
        );

        return new DavResponse($this->invoker->invoke($server));
    }

    /**
     * Reads the Authorization header, falling back to the PHP auth server
     * variables for setups that do not forward the header to PHP.
     */
    private function authorizationHeader(): string {
        $header = $this->request->getHeader('Authorization');
        if ($header !== '') {
            return $header;
        }
        $user = $_SERVER['PHP_AUTH_USER'] ?? null;
        $password = $_SERVER['PHP_AUTH_PW'] ?? null;
        if (is_string($user) && $user !== '') {
            return 'Basic ' . base64_encode($user . ':' . (is_string($password) ? $password : ''));
        }
        return '';
    }

    /**
     * @return array<string, string>
     */
    private function forwardedHeaders(): array {
        $headers = [];
        foreach (self::FORWARDED_HEADERS as $name) {
            $value = $this->request->getHeader($name);
            if ($value !== '') {
                $headers[$name] = $value;
            }
        }
        return $headers;
    }

    private function baseUri(): string {
        return rtrim($this->request->getScriptName(), '/') . '/apps/' . Application::APP_ID . '/dav/';
    }
}
