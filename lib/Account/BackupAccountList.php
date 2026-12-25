<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Account;

use OCA\WebdavBackup\AppInfo\Application;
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
	public const CONFIG_KEY_ACCOUNTS = 'accounts';

	/** The single M1 backup account handle (lowercase, fixed). */
	public const M1_HANDLE = 'backup';

	public function __construct(
		private readonly IAppConfig $config,
	) {
	}

	/**
	 * @return list<BackupAccount>
	 */
	public function list(): array {
		$raw = $this->config->getValueString(Application::APP_ID, self::CONFIG_KEY_ACCOUNTS, '', true);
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
	 * Replaces the whole account list. The list is stored as JSON; only
	 * password hashes are persisted, never plaintext secrets.
	 *
	 * @param list<BackupAccount> $accounts
	 */
	public function save(array $accounts): void {
		$payload = array_map(
			static fn (BackupAccount $account): array => $account->toArray(),
			$accounts,
		);
		$this->config->setValueString(
			Application::APP_ID,
			self::CONFIG_KEY_ACCOUNTS,
			json_encode($payload, JSON_THROW_ON_ERROR),
			true,
			true,
		);
	}

	public function findByHandle(string $handle): ?BackupAccount {
		foreach ($this->list() as $account) {
			if (hash_equals($account->handle, $handle)) {
				return $account;
			}
		}
		return null;
	}

	/**
	 * Sets or rotates the password of the single M1 account (handle `backup`).
	 * Returns the newly stored account entry.
	 */
	public function setPassword(string $passwordHash): BackupAccount {
		$account = new BackupAccount(self::M1_HANDLE, $passwordHash);
		$this->save([$account]);
		return $account;
	}

	public function hasAccounts(): bool {
		return $this->list() !== [];
	}

	/**
	 * Removes the transitional spike config keys. Called once when the M1
	 * account model takes over.
	 */
	public function removeSpikeKeys(): void {
		$this->config->deleteKey(Application::APP_ID, 'basic_auth_handle');
		$this->config->deleteKey(Application::APP_ID, 'basic_auth_password_hash');
	}
}
