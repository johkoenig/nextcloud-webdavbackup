<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\AppInfo;

use OCA\WebdavBackup\AppId;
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
    /** Backward-compatible alias for the shared application identifier. */
    public const string APP_ID = AppId::VALUE;

    /**
     * Creates the Nextcloud application bootstrap with the shared app ID.
     */
    public function __construct() {
        parent::__construct(AppId::VALUE);
    }

    /**
     * Registers application services supplied by Nextcloud's bootstrap context.
     *
     * Admin settings are declared in appinfo/info.xml; future mount providers,
     * Sabre plugins, and OCC commands are registered here when implemented.
     *
     * @param IRegistrationContext $context Nextcloud service-registration boundary
     */
    #[\Override]
    public function register(IRegistrationContext $context): void {
        // Admin section and settings are declared in appinfo/info.xml (<settings>).
        // Registrations (mount provider, sabre plugin, occ commands) are added here as they are implemented.
    }

    /**
     * Boots the application after all server registrations are complete.
     *
     * No boot-time action is required in the current read-only endpoint.
     *
     * @param IBootContext $context Nextcloud post-registration boot boundary
     */
    #[\Override]
    public function boot(IBootContext $context): void {
    }
}
