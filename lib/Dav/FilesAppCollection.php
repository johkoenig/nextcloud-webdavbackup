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

final class FilesAppCollection extends DAV\Collection {
    public const CONFIG_KEY_EXPOSED_HOME_USERS = 'exposed_home_users';
    private readonly ManifestGenerator $manifestGenerator;

    public function __construct(
        private readonly IAppConfig $config,
        private readonly IRootFolder $rootFolder,
        private readonly IUserManager $userManager,
        ?ManifestGenerator $manifestGenerator = null,
    ) {
        $this->manifestGenerator = $manifestGenerator ?? new ManifestGenerator($config);
    }

    #[\Override]
    public function getName(): string {
        return 'files';
    }

    #[\Override]
    public function getChildren(): array {
        $children = [];
        $userFolders = [];
        foreach ($this->exposedHomeUserIds() as $uid) {
            $user = $this->userManager->get($uid);
            if (!$user instanceof IUser || $user->isEnabled() !== true) {
                continue;
            }
            try {
                $folder = $this->rootFolder->getUserFolder($uid);
            } catch (NotFoundException) {
                continue;
            }
            $userFolders[$uid] = $folder;
            $children[] = new UserHomeCollection($folder, $uid, $this->config, $this->manifestGenerator);
        }
        $manifest = new ManifestNode(
            fn (): string => $this->manifestGenerator->generateApp('files', $userFolders),
            $this->manifestGenerator->getLastModified(),
        );
        return [$manifest, ...$children];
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
            return [];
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
