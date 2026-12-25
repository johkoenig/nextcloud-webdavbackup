<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Controller;

use OCA\WebdavBackup\Account\BackupAccountList;
use OCA\WebdavBackup\Account\PasswordGenerator;
use OCA\WebdavBackup\Account\PasswordPolicy;
use OCA\WebdavBackup\Account\PasswordPolicyViolationException;
use OCP\AppFramework\Controller;
use OCP\AppFramework\Http;
use OCP\AppFramework\Http\JSONResponse;
use OCP\IRequest;
use OCP\Security\IHasher;

/**
 * API endpoints backing the admin settings page (issue #91).
 *
 * All endpoints require an authenticated Nextcloud administrator with a valid
 * CSRF token (app framework defaults; no @NoAdminRequired / @NoCSRFRequired).
 * Secrets are never logged and never returned except exactly once directly
 * after being set or generated.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class SettingsController extends Controller {
	public function __construct(
		string $appName,
		IRequest $request,
		private readonly BackupAccountList $accountList,
		private readonly PasswordPolicy $passwordPolicy,
		private readonly PasswordGenerator $passwordGenerator,
		private readonly IHasher $hasher,
	) {
		parent::__construct($appName, $request);
	}

	/**
	 * Returns whether the M1 backup account currently has a password set.
	 *
	 * @return JSONResponse<Http::STATUS_OK, array{handle: string, hasPassword: bool}, array{}>
	 */
	public function status(): JSONResponse {
		return new JSONResponse([
			'handle' => BackupAccountList::M1_HANDLE,
			'hasPassword' => $this->accountList->hasAccounts(),
		]);
	}

	/**
	 * Sets or rotates the password of the M1 backup account (handle `backup`).
	 * The new secret is returned exactly once; only its hash is stored.
	 *
	 * @return JSONResponse<Http::STATUS_OK, array{handle: string, password: string}, array{}>|JSONResponse<Http::STATUS_BAD_REQUEST, array{message: string}, array{}>
	 */
	public function setPassword(): JSONResponse {
		$password = $this->request->getParam('password');
		if (!is_string($password) || $password === '') {
			return new JSONResponse(
				['message' => 'Missing password.'],
				Http::STATUS_BAD_REQUEST,
			);
		}
		try {
			$this->passwordPolicy->validate($password);
		} catch (PasswordPolicyViolationException $e) {
			return new JSONResponse(
				['message' => $e->getMessage()],
				Http::STATUS_BAD_REQUEST,
			);
		}
		$this->accountList->setPassword($this->hasher->hash($password));
		$this->accountList->removeSpikeKeys();
		return new JSONResponse([
			'handle' => BackupAccountList::M1_HANDLE,
			'password' => $password,
		]);
	}

	/**
	 * Generates a new 32-character password (no `:`) and stores its hash as
	 * the M1 backup account password. The generated secret is returned exactly
	 * once.
	 *
	 * @return JSONResponse<Http::STATUS_OK, array{handle: string, password: string}, array{}>
	 */
	public function generatePassword(): JSONResponse {
		$password = $this->passwordGenerator->generate();
		$this->accountList->setPassword($this->hasher->hash($password));
		$this->accountList->removeSpikeKeys();
		return new JSONResponse([
			'handle' => BackupAccountList::M1_HANDLE,
			'password' => $password,
		]);
	}
}
