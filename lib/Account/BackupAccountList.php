<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Account;

use OCA\WebdavBackup\AppId;
use OCP\IAppConfig;

/**
 * Stores and loads the backup account list from the app config.
 *
 * The account list is a JSON array stored under a single app config key. M1
 * ships with exactly one account, handle `backup` (lowercase); further accounts
 * are appended post-M1 without a model change (ADR-0003). This replaces the
 * transitional spike config keys `basic_auth_handle` and
 * `basic_auth_password_hash`.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class BackupAccountList {
    /** Application configuration key containing the JSON account list. */
    public const CONFIG_KEY_ACCOUNTS = 'accounts';

    /** The single M1 backup account handle (lowercase, fixed). */
    public const M1_HANDLE = 'backup';

    /**
     * Creates the account-list repository with its configuration boundary.
     *
     * @param IAppConfig $config Nextcloud application configuration reader and writer
     */
    public function __construct(
        private readonly IAppConfig $config,
    ) {
    }

    /**
     * Loads all valid account entries from the JSON app-config value.
     *
     * Invalid entries are skipped; an empty or invalid list produces no account
     * and therefore fails closed during authentication.
     *
     * @return list<BackupAccount> Validated accounts in their configured order
     */
    public function list(): array {
        $raw = $this->config->getValueString(AppId::VALUE, self::CONFIG_KEY_ACCOUNTS, '', true);
        if ($raw === '') {
            return [];
        }
        $decoded = json_decode($raw, true);
        if (!is_array($decoded)) {
            return [];
        }
        $accounts = [];
        foreach ($decoded as $entry) {
            if (!is_array($entry)) {
                continue;
            }
            $account = BackupAccount::fromArray($entry);
            if ($account !== null) {
                $accounts[] = $account;
            }
        }
        return $accounts;
    }

    /**
     * Replaces the whole account list with hash-only JSON entries.
     *
     * @param list<BackupAccount> $accounts Complete replacement list in persistence order
     * @throws \JsonException When the account payload cannot be encoded as JSON
     */
    public function save(array $accounts): void {
        $payload = array_map(
            static fn (BackupAccount $account): array => $account->toArray(),
            $accounts,
        );
        $this->config->setValueString(
            AppId::VALUE,
            self::CONFIG_KEY_ACCOUNTS,
            json_encode($payload, JSON_THROW_ON_ERROR),
            true,
            true,
        );
    }

    /**
     * Finds one account by constant-time handle comparison.
     *
     * @param string $handle Backup handle supplied by the authentication boundary
     * @return BackupAccount|null Matching account, or null when the handle is unknown
     */
    public function findByHandle(string $handle): ?BackupAccount {
        foreach ($this->list() as $account) {
            if (hash_equals($account->handle, $handle)) {
                return $account;
            }
        }
        return null;
    }

    /**
     * Sets or rotates the password hash of the single M1 account.
     *
     * @param string $passwordHash New IHasher hash; plaintext passwords are never accepted here
     * @return BackupAccount Newly stored M1 account entry
     * @throws \JsonException When the replacement account list cannot be encoded
     */
    public function setPassword(string $passwordHash): BackupAccount {
        $account = new BackupAccount(self::M1_HANDLE, $passwordHash);
        $this->save([$account]);
        return $account;
    }

    /**
     * Returns whether at least one valid backup account is configured.
     *
     * @return bool True when the account list contains an account
     */
    public function hasAccounts(): bool {
        return $this->list() !== [];
    }

    /**
     * Removes the transitional spike keys after the M1 account model takes over.
     */
    public function removeSpikeKeys(): void {
        $this->config->deleteKey(AppId::VALUE, 'basic_auth_handle');
        $this->config->deleteKey(AppId::VALUE, 'basic_auth_password_hash');
    }
}
