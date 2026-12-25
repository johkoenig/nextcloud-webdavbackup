<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\AppInfo;

use OCP\AppFramework\App;
use OCP\AppFramework\Bootstrap\IBootContext;
use OCP\AppFramework\Bootstrap\IBootstrap;
use OCP\AppFramework\Bootstrap\IRegistrationContext;

/**
 * Application bootstrap class, instantiated by the Nextcloud server.
 *
 * @psalm-api The Nextcloud server instantiates this class by convention; it is
 * not referenced from inside this repository.
 */
class Application extends App implements IBootstrap {
    public const string APP_ID = 'webdavbackup';

    public function __construct() {
        parent::__construct(self::APP_ID);
    }

    #[\Override]
    public function register(IRegistrationContext $context): void {
        // Admin section and settings are declared in appinfo/info.xml (<settings>).
        // Registrations (mount provider, sabre plugin, occ commands) are added here as they are implemented.
    }

    #[\Override]
    public function boot(IBootContext $context): void {
    }
}
