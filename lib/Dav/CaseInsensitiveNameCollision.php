<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Dav;

use Sabre\DAV\Exception\Forbidden;

/**
 * Maps a case-insensitive name collision in the backup DAV tree to the public
 * HTTP 403 contract.
 *
 * The message intentionally names both colliding DAV paths so backup clients can
 * resolve the collision manually before retrying (ADR-0012, issue #96).
 */
final class CaseInsensitiveNameCollision extends Forbidden {
    /**
     * Creates the public collision refusal naming both colliding DAV paths.
     *
     * @param string $firstPath DAV path of the first colliding entry; collections carry a trailing slash
     * @param string $secondPath DAV path of the second colliding entry; collections carry a trailing slash
     */
    public function __construct(string $firstPath, string $secondPath) {
        parent::__construct(
            "Case-insensitive name collision detected:\n"
            . '  ' . $firstPath . "\n"
            . '  ' . $secondPath . "\n"
            . 'Both would collide on case-insensitive filesystems. Resolve manually before backup.',
        );
    }
}
