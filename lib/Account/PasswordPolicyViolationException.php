<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Account;

/**
 * Thrown when a backup account password violates the app minimum-length rule
 * or the instance password policy.
 *
 * @psalm-api Thrown by PasswordPolicy and caught by the settings controller.
 */
final class PasswordPolicyViolationException extends \Exception {
}
