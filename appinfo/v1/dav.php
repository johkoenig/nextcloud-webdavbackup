<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

/**
 * DAV endpoint entry point, included from Nextcloud's remote.php.
 *
 * remote.php bootstraps Nextcloud (OC::init() on NC 34 via lib/base.php;
 * OC::boot() + OC::initForRequest() on NC 35) and loads this app, but never
 * runs OC::handleRequest(). The core login handling, which rejects Basic Auth
 * credentials that are not Nextcloud user credentials with a 401 before
 * routing (see #23), is therefore skipped. This file maps the request onto
 * the DAV endpoint and emits the Sabre response directly.
 *
 * Required variables provided by remote.php: $baseuri, $service.
 *
 * The DAV tree is reachable at /remote.php/webdavbackup/dav/. The service
 * root /remote.php/webdavbackup/ is reserved for future non-DAV endpoints
 * (status.php, health check, version info); every path below it without the
 * /dav/ prefix is answered 404 by the router placeholder for now, and the
 * un-prefixed DAV paths of earlier revisions return 404 as well (issue #84,
 * ADR-0010). The service is registered automatically when the app is enabled
 * for the first time (or re-enabled after a disable) via the <remote> section
 * in appinfo/info.xml;
 * Nextcloud's Installer sets core::remote_webdavbackup from it during
 * installApp(). Already-enabled installations register explicitly once:
 *   occ config:app:set core remote_webdavbackup --value="webdavbackup/appinfo/v1/dav.php"
 */

// Guard against direct access: this file is only valid when included from
// remote.php, which defines $baseuri and $service after bootstrapping.
if (!isset($baseuri, $service)) {
    http_response_code(404);
    echo 'Not found';
    return;
}

use OCA\WebdavBackup\AppId;
use OCA\WebdavBackup\Account\BackupAccountList;
use OCA\WebdavBackup\Auth\AuthorizationHeaderReader;
use OCA\WebdavBackup\Auth\BasicAuthParser;
use OCA\WebdavBackup\Auth\BackupAccountAuth;
use OCA\WebdavBackup\Dav\BackupRootCollection;
use OCA\WebdavBackup\Dav\DavEndpoint;
use OCA\WebdavBackup\Dav\DavInvoker;
use OCA\WebdavBackup\Dav\DavResponseEmitter;
use OCA\WebdavBackup\Dav\DavServerFactory;
use OCA\WebdavBackup\Routing\ServiceRouter;
use OCP\App\IAppManager;
use OCP\Files\IRootFolder;
use OCP\IAppConfig;
use OCP\IRequest;
use OCP\IUserManager;
use OCP\Security\IHasher;

$appManager = \OCP\Server::get(IAppManager::class);
if (!$appManager->isEnabledForUser(AppId::VALUE)) {
    http_response_code(404);
    echo 'Not found';
    return;
}

$request = \OCP\Server::get(IRequest::class);
$config = \OCP\Server::get(IAppConfig::class);
$hasher = \OCP\Server::get(IHasher::class);
$rootFolder = \OCP\Server::get(IRootFolder::class);
$userManager = \OCP\Server::get(IUserManager::class);

$requestUri = $_SERVER['REQUEST_URI'] ?? '';
$rawPath = is_string($requestUri) ? explode('?', $requestUri, 2)[0] : '';

$route = (new ServiceRouter())->route($rawPath, $baseuri);
if ($route['kind'] !== 'dav') {
    // Router placeholder: every path below the service root without the /dav/
    // prefix is reserved for future non-DAV endpoints and returns 404 for now
    // (issue #84, ADR-0010). This fails closed before authentication and
    // exposes no data.
    http_response_code(404);
    echo 'Not found';
    return;
}
$davPath = $route['path'];
$davBaseUri = $route['baseUri'];

$headers = [];
foreach ($_SERVER as $key => $value) {
    if (str_starts_with($key, 'HTTP_') && is_string($value)) {
        $headers[str_replace('_', '-', substr($key, 5))] = $value;
    }
}
if (isset($_SERVER['CONTENT_TYPE']) && is_string($_SERVER['CONTENT_TYPE'])) {
    $headers['Content-Type'] = $_SERVER['CONTENT_TYPE'];
}

$body = fopen('php://input', 'r');

$endpoint = new DavEndpoint(
    new BasicAuthParser(),
    new BackupAccountAuth(new BackupAccountList($config), $hasher),
    new DavServerFactory(new BackupRootCollection($config, $rootFolder, $userManager)),
    new DavInvoker(),
);

try {
    $response = $endpoint->handle(
        (new AuthorizationHeaderReader())->read(),
        $request->getMethod(),
        $davPath,
        $headers,
        $body === false ? null : $body,
        $davBaseUri,
    );
} catch (\Throwable $e) {
    error_log('WebDAV backup endpoint failed: ' . $e::class);
    http_response_code(500);
    header('Content-Type: application/xml; charset=utf-8');
    echo '<?xml version="1.0"?><d:error xmlns:d="DAV:" xmlns:s="http://sabre.io/dav"><s:message>Internal server error</s:message></d:error>';
    return;
} finally {
    if (is_resource($body)) {
        fclose($body);
    }
}

(new DavResponseEmitter())->emit($response);
