<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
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
    /** Required number of characters in every generated password. */
    public const LENGTH = 32;

    /** Upper/lowercase letters and digits; no `:` (Basic Auth separator). */
    private const ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';

    /**
     * Creates the generator with Nextcloud's cryptographic random source.
     *
     * @param ISecureRandom $random Cryptographically secure random generator
     */
    public function __construct(
        private readonly ISecureRandom $random,
    ) {
    }

    /**
     * Generates one password from the Basic-Auth-safe alphabet.
     *
     * @return string Random 32-character password without a colon separator
     */
    public function generate(): string {
        return $this->random->generate(self::LENGTH, self::ALPHABET);
    }
}
