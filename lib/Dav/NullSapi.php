<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Dav;

use Sabre\HTTP\ResponseInterface;
use Sabre\HTTP\Sapi;

/**
 * Sapi stand-in that never emits the response itself.
 *
 * Sabre's server sends the response directly through the Sapi in a few code
 * paths (for example when preconditions fail). Inside the Nextcloud app
 * framework the response must instead be returned to the framework, which
 * emits it. This stand-in suppresses every direct emission; the DAV response
 * is wrapped into a DavResponse by the controller.
 *
 * @psalm-api Instantiated by the DAV server factory.
 */
final class NullSapi extends Sapi {
    #[\Override]
    public static function sendResponse(ResponseInterface $response): void {
        // Intentionally empty: the app framework emits the response.
    }
}
