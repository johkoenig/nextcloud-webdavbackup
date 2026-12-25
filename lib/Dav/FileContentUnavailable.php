<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Dav;

use Sabre\DAV\Exception as DavException;

/**
 * Raised when Nextcloud cannot open a requested file content stream.
 *
 * The DAV boundary sanitizes this HTTP 500 and never exposes local paths.
 */
final class FileContentUnavailable extends DavException {
    /** Creates the sanitized file-stream failure with HTTP status 500. */
    public function __construct() {
        parent::__construct('Could not open file content');
    }
}
