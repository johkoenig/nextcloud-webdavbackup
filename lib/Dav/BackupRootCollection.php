<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Dav;

use OCA\WebdavBackup\AppInfo\Application;
use OCP\Files\IRootFolder;
use OCP\Files\NotFoundException;
use OCP\IAppConfig;
use OCP\IUser;
use OCP\IUserManager;
use Sabre\DAV;

/**
 * Root collection of the backup DAV tree: one read-only home collection
 * per configured user ID.
 *
 * Spike stage: the exposed user IDs come from the app config key
 * "exposed_home_users" (JSON list, set via occ config:app:set). Missing or
 * deleted users are skipped (fail closed). The M1 scope and profile model
 * replaces this configuration.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class BackupRootCollection extends DAV\Collection {
    public const CONFIG_KEY_EXPOSED_HOME_USERS = 'exposed_home_users';

    public function __construct(
        private readonly IAppConfig $config,
        private readonly IRootFolder $rootFolder,
        private readonly IUserManager $userManager,
    ) {
    }

    #[\Override]
    public function getName(): string {
        return 'webdavbackup';
    }

    #[\Override]
    public function getChildren(): array {
        $children = [];
        foreach ($this->exposedHomeUserIds() as $uid) {
            $user = $this->userManager->get($uid);
            if (!$user instanceof IUser || $user->isEnabled() !== true) {
                continue; // deleted or disabled user: fail closed, expose nothing
            }
            try {
                $folder = $this->rootFolder->getUserFolder($uid);
            } catch (NotFoundException) {
                continue; // deleted user: fail closed, expose nothing
            }
            $children[] = new HomeDirectoryNode($folder, $uid, $this->config);
        }
        return $children;
    }

    /**
     * @return list<string>
     */
    private function exposedHomeUserIds(): array {
        $json = $this->config->getValueString(Application::APP_ID, self::CONFIG_KEY_EXPOSED_HOME_USERS);
        if ($json === '') {
            return [];
        }
        try {
            $decoded = json_decode($json, true, 512, JSON_THROW_ON_ERROR);
        } catch (\JsonException) {
            return []; // invalid config: fail closed, expose nothing
        }
        if (!is_array($decoded)) {
            return [];
        }
        $uids = [];
        /** @psalm-suppress MixedAssignment JSON values are mixed by nature and validated below. */
        foreach ($decoded as $entry) {
            if (is_string($entry) && $entry !== '') {
                $uids[] = $entry;
            }
        }
        return $uids;
    }
}
