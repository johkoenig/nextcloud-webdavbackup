<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Dav;

use OCA\WebdavBackup\Manifest\ExposedHomeUsers;
use OCA\WebdavBackup\Manifest\ManifestGenerator;
use OCP\Files\IRootFolder;
use OCP\Files\NotFoundException;
use OCP\IAppConfig;
use OCP\IUser;
use OCP\IUserManager;
use Sabre\DAV;

/**
 * Exposes the files application, its manifest, and configured user homes.
 *
 * Deleted, disabled, and missing users are skipped at the adapter boundary.
 * Invalid exposed-home configuration is translated to HTTP 500 rather than
 * silently producing an incomplete backup tree.
 */
final class FilesAppCollection extends DAV\Collection {
    /** DAV collection name and tree path segment of the files application. */
    public const string NAME = 'files';

    /** Backward-compatible alias for the domain configuration key. */
    public const string CONFIG_KEY_EXPOSED_HOME_USERS = ExposedHomeUsers::CONFIG_KEY;

    /**
     * Domain generator shared with the parent and child collections.
     *
     * @var ManifestGenerator
     */
    private readonly ManifestGenerator $manifestGenerator;

    /**
     * Validating reader for the configured exposed user IDs.
     *
     * @var ExposedHomeUsers
     */
    private readonly ExposedHomeUsers $exposedHomeUsers;

    /**
     * Creates the files collection and its default domain collaborators.
     *
     * @param IAppConfig $config Nextcloud application configuration reader
     * @param IRootFolder $rootFolder Nextcloud root folder used to resolve user homes
     * @param IUserManager $userManager Nextcloud user manager used for enabled-user checks
     * @param string $path DAV path of this collection relative to the backup root, without trailing slash
     * @param ManifestGenerator|null $manifestGenerator Optional shared generator for consistent timestamps
     * @param ExposedHomeUsers|null $exposedHomeUsers Optional validating configuration reader
     */
    public function __construct(
        private readonly IAppConfig $config,
        private readonly IRootFolder $rootFolder,
        private readonly IUserManager $userManager,
        private readonly string $path,
        ?ManifestGenerator $manifestGenerator = null,
        ?ExposedHomeUsers $exposedHomeUsers = null,
    ) {
        $this->manifestGenerator = $manifestGenerator ?? new ManifestGenerator($config);
        $this->exposedHomeUsers = $exposedHomeUsers ?? new ExposedHomeUsers($config);
    }

    /**
     * Returns the technical application ID used as the DAV collection name.
     *
     * @return string Technical application ID `files`
     */
    #[\Override]
    public function getName(): string {
        return self::NAME;
    }

    /**
     * Builds the application manifest and all enabled exposed-user collections.
     *
     * @return list<DAV\Node> Manifest node followed by exposed user-home collections
     * @throws InvalidExposedHomeUsersConfiguration When exposed_home_users contains invalid configuration
     * @throws CaseInsensitiveNameCollision When a user home name collides with the app manifest on case-insensitive filesystems
     */
    #[\Override]
    public function getChildren(): array {
        $userFolders = [];
        $userHomes = [];
        foreach (ManifestErrorTranslator::exposedHomeUserIds($this->exposedHomeUsers) as $uid) {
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
            $userHomes[] = new UserHomeCollection($folder, $uid, $this->config, $this->path . '/' . $uid, $this->manifestGenerator);
        }
        $manifest = new ManifestNode(
            fn (): string => ManifestErrorTranslator::app($this->manifestGenerator, self::NAME, $userFolders),
            $this->manifestGenerator->getLastModified(),
        );
        $entries = [['name' => $manifest->getName(), 'collection' => false]];
        foreach ($userHomes as $home) {
            $entries[] = ['name' => $home->getName(), 'collection' => true];
        }
        CaseCollisionGuard::assertNoCollisions($entries, $this->path);
        return [$manifest, ...$userHomes];
    }
}
