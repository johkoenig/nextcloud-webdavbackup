<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Controller;

use OCA\Files\Service\SettingsService as FilesSettingsService;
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
 * API endpoints backing the admin settings page (issues #91, #97).
 *
 * All endpoints require an authenticated Nextcloud administrator with a valid
 * CSRF token (app framework defaults; no @NoAdminRequired / @NoCSRFRequired).
 * Secrets are never logged and never returned except exactly once directly
 * after being set or generated.
 *
 * The Windows-compatibility status is read through the files app's
 * SettingsService, the same canonical source used by the `occ
 * files:windows-compatible-filenames` command and the Nextcloud administration
 * UI. There is no OCP API exposing the derived boolean; the files app is a
 * core app present on every supported Nextcloud version (34–35), and the
 * method has been stable across that window.
 *
 * @api Instantiated by the Nextcloud DI container.
 */
final class SettingsController extends Controller {
	/**
	 * Creates the admin API with its account, policy, generator, hash, and
	 * files-settings collaborators.
	 *
	 * @param string $appName Nextcloud application ID passed to the framework controller
	 * @param IRequest $request Current admin request used for parameters and CSRF checks
	 * @param BackupAccountList $accountList Account repository used for status and password storage
	 * @param PasswordPolicy $passwordPolicy Validator for administrator-supplied passwords
	 * @param PasswordGenerator $passwordGenerator Secure generator for one-time passwords
	 * @param IHasher $hasher Nextcloud hash boundary used before persistence
	 * @param FilesSettingsService $filesSettingsService Canonical reader for the Nextcloud Windows-compatibility setting
	 */
	public function __construct(
		string $appName,
		IRequest $request,
		private readonly BackupAccountList $accountList,
		private readonly PasswordPolicy $passwordPolicy,
		private readonly PasswordGenerator $passwordGenerator,
		private readonly IHasher $hasher,
		private readonly FilesSettingsService $filesSettingsService,
	) {
		parent::__construct($appName, $request);
	}

	/**
	 * Returns the backup account state and the Windows-compatibility setting.
	 *
	 * @return JSONResponse<Http::STATUS_OK, array{handle: string, hasPassword: bool, windowsCompatibility: bool}, array{}>
	 *          Current handle, whether a password hash is configured, and whether
	 *          Nextcloud enforces Windows-compatible filenames.
	 */
	public function status(): JSONResponse {
		return new JSONResponse([
			'handle' => BackupAccountList::M1_HANDLE,
			'hasPassword' => $this->accountList->findByHandle(BackupAccountList::M1_HANDLE) !== null,
			'windowsCompatibility' => $this->filesSettingsService->hasFilesWindowsSupport(),
		]);
	}

	/**
	 * Sets or rotates the password of the M1 backup account (handle `backup`).
	 * The new secret is returned exactly once; only its hash is stored.
	 *
	 * @return JSONResponse<Http::STATUS_OK, array{handle: string, password: string}, array{}>|JSONResponse<Http::STATUS_BAD_REQUEST, array{message: string}, array{}>
	 *          One-time secret response or a bad-request validation error.
	 * @throws \JsonException When the replacement account list cannot be encoded.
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
	 *          One-time generated secret and its backup handle.
	 * @throws \JsonException When the replacement account list cannot be encoded.
	 */
	public function generatePassword(): JSONResponse {
		$password = $this->passwordGenerator->generate();
		$this->accountList->setPassword($this->hasher->hash($password));
		return new JSONResponse([
			'handle' => BackupAccountList::M1_HANDLE,
			'password' => $password,
		]);
	}
}
