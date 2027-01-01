<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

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
 * @api Instantiated by the Nextcloud DI container.
 */
final class PasswordPolicy {
    /** Minimum number of characters enforced independently of optional apps. */
    public const MIN_LENGTH = 16;

    /**
     * Creates the validator with Nextcloud's event-dispatch boundary.
     *
     * @param IEventDispatcher $dispatcher Dispatcher for the optional instance password policy
     */
    public function __construct(
        private readonly IEventDispatcher $dispatcher,
    ) {
    }

    /**
     * Validates length first and then honours an installed instance policy.
     *
     * @param string $password Plaintext candidate used only for validation and never persisted
     * @throws PasswordPolicyViolationException When the app minimum or instance policy rejects the password
     */
    public function validate(string $password): void {
        if (mb_strlen($password, 'UTF-8') < self::MIN_LENGTH) {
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
