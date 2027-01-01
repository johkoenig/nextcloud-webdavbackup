<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Settings;

use OCA\WebdavBackup\AppId;
use OCP\AppFramework\Http\TemplateResponse;
use OCP\Settings\ISettings;
use OCP\Util;

/**
 * Admin settings page hosting the backup account password workflow
 * (issue #91). The Vue 3 frontend is built with the Nextcloud Vite config.
 *
 * @api Instantiated by the Nextcloud DI container.
 */
final class AdminSettings implements ISettings {
    /**
     * Registers the settings script and renders the admin template.
     *
     * @return TemplateResponse<*, *> Rendered `settings/admin` template response
     */
    #[\Override]
    public function getForm(): TemplateResponse {
        Util::addScript(AppId::VALUE, 'webdavbackup-main');
        Util::addStyle(AppId::VALUE, 'webdavbackup-main');
        return new TemplateResponse(AppId::VALUE, 'settings/admin');
    }

    /**
     * Returns the settings section that hosts this form.
     *
     * @return string Shared Nextcloud application ID
     */
    #[\Override]
    public function getSection(): string {
        return AppId::VALUE;
    }

    /**
     * Returns the form ordering weight within its section.
     *
     * @return int Navigation priority assigned to this form
     */
    #[\Override]
    public function getPriority(): int {
        return 10;
    }
}
