<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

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
 * @api Instantiated by the Nextcloud DI container.
 */
final class BackupAccountAuth {
	/** Valid synthetic bcrypt hash used to keep handle mismatches on the hash-verification path. */
	private const string DUMMY_PASSWORD_HASH = '$2y$10$y4bxfUdFT5ftVI42UvPoN.qVF9.EppXM5.RyOXHndRwevZahOS.fK';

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
	 * Every account performs one hash verification. Non-matching handles use a
	 * valid dummy hash so handle enumeration does not bypass the hash work.
	 *
	 * @param BasicCredentials $credentials Parsed credentials supplied by the authentication boundary
	 * @return bool True only when a handle matches and its hash verifies the password
	 */
	public function verify(BasicCredentials $credentials): bool {
		$accounts = $this->accountList->list();
		if ($accounts === []) {
			$this->hasher->verify($credentials->password, self::DUMMY_PASSWORD_HASH);
			return false;
		}

		foreach ($accounts as $account) {
			$handleMatches = hash_equals($account->handle, $credentials->handle);
			$passwordHash = $handleMatches ? $account->passwordHash : self::DUMMY_PASSWORD_HASH;
			$passwordMatches = $this->hasher->verify($credentials->password, $passwordHash);
			if ($handleMatches && $passwordMatches) {
				return true;
			}
		}
		return false;
	}
}
