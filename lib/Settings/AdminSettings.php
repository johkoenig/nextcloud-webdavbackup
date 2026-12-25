<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Settings;

use OCA\WebdavBackup\AppId;
use OCP\AppFramework\Http\TemplateResponse;
use OCP\Settings\ISettings;
use OCP\Util;

/**
 * Admin settings page hosting the backup account password workflow
 * (issue #91). The frontend is a vanilla JS file served from js/ (no build
 * step); a Vue rebuild is tracked as a follow-up.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class AdminSettings implements ISettings {
    /**
     * Registers the settings script and renders the admin template.
     *
     * @return TemplateResponse<*, *> Rendered `settings/admin` template response
     */
    #[\Override]
    public function getForm(): TemplateResponse {
        Util::addScript(AppId::VALUE, 'webdavbackup-settings');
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
