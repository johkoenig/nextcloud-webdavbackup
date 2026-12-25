<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Dav;

use Sabre\DAV\Exception\Forbidden;

/**
 * Maps unsafe per-user encryption to the public HTTP 403 DAV contract.
 */
final class UnsupportedEncryptedContent extends Forbidden {
    /** Response header that identifies the unsupported-encryption contract. */
    public const string STATUS_HEADER = 'X-WebDAV-Backup-Status';

    /** Response header value that identifies unsupported encryption. */
    public const string STATUS_VALUE = 'unsupported-encryption';

    /**
     * Creates the public encryption refusal with an optional domain cause.
     *
     * @param \Throwable|null $previous Domain exception that triggered the DAV translation
     */
    public function __construct(?\Throwable $previous = null) {
        parent::__construct('Encrypted content is not supported in the current key mode', 0, $previous);
    }
}
