<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Account;

use OCP\EventDispatcher\IEventDispatcher;
use OCP\HintException;
use OCP\Security\Events\ValidatePasswordPolicyEvent;

/**
 * Validates a new backup account password.
 *
 * The app's own minimum-length rule (16 characters) is authoritative because
 * the instance password policy is optional. Where a password policy app is
 * installed, the ValidatePasswordPolicyEvent gives it a chance to reject the
 * password with a HintException; that rejection is honoured in addition to the
 * app's own rule.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class PasswordPolicy {
	public const MIN_LENGTH = 16;

	public function __construct(
		private readonly IEventDispatcher $dispatcher,
	) {
	}

	/**
	 * @throws \OCA\WebdavBackup\Account\PasswordPolicyViolationException when the
	 *         password does not satisfy the app minimum length or the instance
	 *         password policy.
	 */
	public function validate(string $password): void {
		if (strlen($password) < self::MIN_LENGTH) {
			throw new PasswordPolicyViolationException(
				'Password must be at least ' . self::MIN_LENGTH . ' characters long.',
			);
		}
		try {
			$this->dispatcher->dispatchTyped(new ValidatePasswordPolicyEvent($password));
		} catch (HintException $e) {
			throw new PasswordPolicyViolationException($e->getHint(), 0, $e);
		}
	}
}
