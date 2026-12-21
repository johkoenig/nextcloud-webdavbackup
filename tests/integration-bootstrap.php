<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

/*
 * Integration test bootstrap.
 *
 * When this app is checked out under <server>/apps/webdavbackup (as the CI
 * workflow does), the server's own test bootstrap is available three levels
 * up. It provides the real OCP/server environment: database, user session,
 * app container and server container. Integration tests exercise real
 * OCP/server behavior rather than faked functionality (EG-TST-01).
 *
 * Running integration tests locally without a server checkout is not
 * supported; use the Docker Compose test instance instead (see
 * build/test-instance/README.md) or let CI run them.
 */

$serverBootstrap = dirname(__DIR__, 3) . '/tests/bootstrap.php';

if (!file_exists($serverBootstrap)) {
    fwrite(STDERR, "Integration tests require a Nextcloud server checkout.\n");
    fwrite(STDERR, "Expected the app at <server>/apps/webdavbackup with the server test bootstrap at <server>/tests/bootstrap.php.\n");
    fwrite(STDERR, "Seen from: " . __DIR__ . "\n");
    exit(1);
}

if (!defined('PHPUNIT_RUN')) {
    define('PHPUNIT_RUN', 1);
}

/*
 * Load the app's autoloader first, then the server's bootstrap. Composer
 * registers autoloaders with prepend=true, so the server's autoloader
 * (registered last) is asked first and its OCP classes take precedence
 * over the app's vendored nextcloud/ocp copy.
 */
require_once dirname(__DIR__) . '/vendor/autoload.php';
require_once $serverBootstrap;

use OCP\App\IAppManager;
use OCP\Server;

Server::get(IAppManager::class)->loadApp('webdavbackup');

OC_Hook::clear();
