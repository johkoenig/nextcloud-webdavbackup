<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Manifest;

/**
 * Raised when exposed_home_users is not a list of non-empty user IDs.
 *
 * Messages contain only fixed configuration diagnostics, never raw configured
 * values, so the DAV boundary can log the cause without disclosing user data.
 */
final class InvalidExposedHomeUsersConfig extends \RuntimeException {
    /**
     * Creates a configuration failure with a fixed public reason.
     *
     * @param string $reason Fixed diagnostic category without configured values
     * @param \Throwable|null $previous Optional parser or validation cause
     */
    public function __construct(string $reason, ?\Throwable $previous = null) {
        parent::__construct('Invalid exposed_home_users configuration: ' . $reason, 0, $previous);
    }
}
