<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Auth;

use OCA\WebdavBackup\AppInfo\Application;
use OCP\IAppConfig;
use OCP\Security\IHasher;

/**
 * Verifies backup account credentials against the app config.
 *
 * Spike stage: a single handle plus password hash live in the app config
 * (set via occ config:app:set). The M1 account model replaces this with
 * multiple token-like handles. Only the hash is stored, never the password.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class BackupAccountAuth {
    public const CONFIG_KEY_HANDLE = 'basic_auth_handle';
    public const CONFIG_KEY_PASSWORD_HASH = 'basic_auth_password_hash';

    public function __construct(
        private readonly IAppConfig $config,
        private readonly IHasher $hasher,
    ) {
    }

    public function verify(BasicCredentials $credentials): bool {
        $expectedHandle = $this->config->getValueString(Application::APP_ID, self::CONFIG_KEY_HANDLE);
        $passwordHash = $this->config->getValueString(Application::APP_ID, self::CONFIG_KEY_PASSWORD_HASH);
        if ($expectedHandle === '' || $passwordHash === '') {
            return false;
        }
        if (!hash_equals($expectedHandle, $credentials->handle)) {
            return false;
        }
        return $this->hasher->verify($credentials->password, $passwordHash);
    }
}
