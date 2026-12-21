<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Dav;

use Sabre\DAV\Exception\Forbidden;

/**
 * Raised when encrypted content cannot be read in the current key mode.
 */
final class UnsupportedEncryptedContent extends Forbidden {
    public const string STATUS_HEADER = 'X-WebDAV-Backup-Status';
    public const string STATUS_VALUE = 'unsupported-encryption';

    public function __construct() {
        parent::__construct('Encrypted content is not supported in the current key mode');
    }
}
