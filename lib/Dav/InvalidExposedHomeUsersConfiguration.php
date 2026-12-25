<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Dav;

use OCA\WebdavBackup\Manifest\InvalidExposedHomeUsersConfig;
use Sabre\DAV\Exception as DavException;

/**
 * Maps invalid exposed-home configuration to a sanitized HTTP 500 DAV error.
 *
 * Sabre's base exception uses HTTP 500 by default. This specific subclass
 * keeps the configuration failure distinguishable without exposing raw values.
 */
final class InvalidExposedHomeUsersConfiguration extends DavException {
    /**
     * Creates the DAV configuration failure with its domain cause preserved.
     *
     * @param InvalidExposedHomeUsersConfig $previous Validated domain configuration failure
     */
    public function __construct(InvalidExposedHomeUsersConfig $previous) {
        parent::__construct('Invalid exposed_home_users configuration', 0, $previous);
    }
}
