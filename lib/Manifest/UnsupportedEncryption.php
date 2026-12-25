<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Manifest;

/**
 * Raised when manifest metadata would describe ciphertext instead of plaintext.
 *
 * The DAV adapter translates this domain exception into the public 403
 * unsupported-encryption contract without making the domain depend on Sabre.
 */
final class UnsupportedEncryption extends \RuntimeException {
}
