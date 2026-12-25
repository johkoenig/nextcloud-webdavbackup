<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Auth;

use OCA\WebdavBackup\Account\BackupAccountList;
use OCP\Security\IHasher;

/**
 * Verifies backup account credentials against the app config account list.
 *
 * M1 account model (ADR-0003): the account list lives in the app config as a
 * JSON list of handle + IHasher password hash entries. Authentication checks
 * the presented credentials against every list entry. Only the hash is stored,
 * never the password. When the list is empty every request fails closed.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class BackupAccountAuth {
	/**
	 * Creates the verifier with its account repository and hash boundary.
	 *
	 * @param BackupAccountList $accountList Repository containing handle and hash entries
	 * @param IHasher $hasher Nextcloud hash verifier for presented passwords
	 */
	public function __construct(
		private readonly BackupAccountList $accountList,
		private readonly IHasher $hasher,
	) {
	}

	/**
	 * Verifies a handle and password against every configured account.
	 *
	 * @param BasicCredentials $credentials Parsed credentials supplied by the authentication boundary
	 * @return bool True only when a handle matches and its hash verifies the password
	 */
	public function verify(BasicCredentials $credentials): bool {
		foreach ($this->accountList->list() as $account) {
			if (!hash_equals($account->handle, $credentials->handle)) {
				continue;
			}
			if ($this->hasher->verify($credentials->password, $account->passwordHash)) {
				return true;
			}
		}
		return false;
	}
}
