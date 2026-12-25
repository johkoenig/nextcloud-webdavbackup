<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Dav;

/**
 * Raised when the PHP output stream cannot be opened for response emission.
 */
final class ResponseEmissionException extends \RuntimeException {
}
