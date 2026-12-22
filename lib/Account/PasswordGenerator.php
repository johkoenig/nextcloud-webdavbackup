<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Account;

use OCP\Security\ISecureRandom;

/**
 * Generates backup account passwords.
 *
 * The generated password is 32 characters long and uses an alphabet of
 * upper/lowercase letters and digits only. The colon (`:`) is excluded because
 * it is the Basic Auth credential separator; a password containing it could
 * not be presented back by clients.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class PasswordGenerator {
	public const LENGTH = 32;

	/** Upper/lowercase letters and digits; no `:` (Basic Auth separator). */
	private const ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';

	public function __construct(
		private readonly ISecureRandom $random,
	) {
	}

	public function generate(): string {
		return $this->random->generate(self::LENGTH, self::ALPHABET);
	}
}
