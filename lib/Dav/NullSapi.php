<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Dav;

use Sabre\HTTP\ResponseInterface;
use Sabre\HTTP\Sapi;

/**
 * Sapi stand-in that never emits the response itself.
 *
 * Sabre's server sends the response directly through the Sapi in a few code
 * paths (for example when preconditions fail). The DAV entry point emits the
 * response itself through the DavResponseEmitter, so this stand-in suppresses
 * every direct emission by the Sabre server.
 *
 * @psalm-api Instantiated by the DAV server factory.
 */
final class NullSapi extends Sapi {
    /**
     * Suppresses direct Sabre response emission.
     *
     * @param ResponseInterface $response Response ignored by this stand-in
     */
    #[\Override]
    public static function sendResponse(ResponseInterface $response): void {
        // Intentionally empty: the DavResponseEmitter emits the response.
    }
}
