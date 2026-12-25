<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Account;

/**
 * One backup account entry: a token-like handle plus its password hash.
 *
 * Backup accounts are not Nextcloud users; they exist only as entries in the
 * app config account list (ADR-0003). Only the IHasher hash is ever stored,
 * never the plaintext password.
 *
 * @psalm-api Used by the account list, the auth verifier, and the settings controller.
 */
final class BackupAccount {
    /**
     * Creates one immutable backup account entry.
     *
     * @param string $handle Token-like backup handle that is not a Nextcloud user ID
     * @param string $passwordHash IHasher hash stored instead of the plaintext password
     */
    public function __construct(
        public readonly string $handle,
        public readonly string $passwordHash,
    ) {
    }

    /**
     * Converts the account to its persistent app-config representation.
     *
     * @return array{handle: string, passwordHash: string} Handle and hash fields stored as JSON
     */
    public function toArray(): array {
        return [
            'handle' => $this->handle,
            'passwordHash' => $this->passwordHash,
        ];
    }

    /**
     * Restores an account only when both persistent fields are non-empty strings.
     *
     * @param array<array-key, mixed> $data Decoded app-config entry with untrusted value types
     * @return self|null Validated account, or null when the entry is incomplete or invalid
     */
    public static function fromArray(array $data): ?self {
        $handle = $data['handle'] ?? null;
        $passwordHash = $data['passwordHash'] ?? null;
        if (!is_string($handle) || $handle === '' || !is_string($passwordHash) || $passwordHash === '') {
            return null;
        }
        return new self($handle, $passwordHash);
    }
}
