<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Settings;

use OCA\WebdavBackup\AppId;
use OCP\IL10N;
use OCP\IURLGenerator;
use OCP\Settings\IIconSection;

/**
 * Admin settings section for the WebDAV Backup app (issue #91).
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class AdminSection implements IIconSection {
    /**
     * Creates the section with localization and URL generation boundaries.
     *
     * @param IL10N $l10n Localization boundary for the translated section name
     * @param IURLGenerator $urlGenerator URL boundary for the section icon
     */
    public function __construct(
        private readonly IL10N $l10n,
        private readonly IURLGenerator $urlGenerator,
    ) {
    }

    /**
     * Returns the stable settings-section identifier.
     *
     * @return string Shared Nextcloud application ID
     */
    #[\Override]
    public function getID(): string {
        return AppId::VALUE;
    }

    /**
     * Returns the localized section name shown in admin settings.
     *
     * @return string Translated `WebDAV Backup` section name
     */
    #[\Override]
    public function getName(): string {
        return $this->l10n->t('WebDAV Backup');
    }

    /**
     * Returns the section ordering weight in the admin navigation.
     *
     * @return int Navigation priority assigned to this section
     */
    #[\Override]
    public function getPriority(): int {
        return 75;
    }

    /**
     * Returns the URL of the application icon.
     *
     * @return string Generated URL for the bundled `app.svg` icon
     */
    #[\Override]
    public function getIcon(): string {
        return $this->urlGenerator->imagePath(AppId::VALUE, 'app.svg');
    }
}
