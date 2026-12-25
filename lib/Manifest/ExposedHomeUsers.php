<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Manifest;

use OCA\WebdavBackup\AppId;
use OCP\IAppConfig;

/**
 * Reads and validates the configured user IDs exposed below the files app.
 *
 * Invalid JSON, non-list values, and invalid entries fail closed instead of
 * silently turning a backup into an empty or incomplete tree.
 */
final class ExposedHomeUsers {
    /** Application configuration key containing the JSON user-ID list. */
    public const string CONFIG_KEY = 'exposed_home_users';

    /**
     * Creates the configuration reader.
     *
     * @param IAppConfig $config Nextcloud application configuration reader
     */
    public function __construct(
        private readonly IAppConfig $config,
    ) {
    }

    /**
     * Returns the validated user IDs in their configured order.
     *
     * @return list<string> Non-empty Nextcloud user IDs
     * @throws InvalidExposedHomeUsersConfig When the configured value is not a list of non-empty strings
     */
    public function ids(): array {
        $json = $this->config->getValueString(AppId::VALUE, self::CONFIG_KEY, '');
        if ($json === '') {
            return [];
        }
        try {
            $decoded = json_decode($json, true, 512, JSON_THROW_ON_ERROR);
        } catch (\JsonException $exception) {
            throw new InvalidExposedHomeUsersConfig('malformed JSON', $exception);
        }
        if (!is_array($decoded) || !array_is_list($decoded)) {
            throw new InvalidExposedHomeUsersConfig('expected a JSON list');
        }
        $uids = [];
        /** @psalm-suppress MixedAssignment JSON entries are mixed until validated below. */
        foreach ($decoded as $entry) {
            if (!is_string($entry) || $entry === '') {
                throw new InvalidExposedHomeUsersConfig('expected only non-empty string user IDs');
            }
            $uids[] = $entry;
        }
        return $uids;
    }
}
