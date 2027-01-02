<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\Synthetic_Password_Policy\AppInfo;

use OCA\Synthetic_Password_Policy\Listener\PasswordPolicyListener;
use OCP\AppFramework\App;
use OCP\AppFramework\Bootstrap\IBootContext;
use OCP\AppFramework\Bootstrap\IBootstrap;
use OCP\AppFramework\Bootstrap\IRegistrationContext;
use OCP\Security\Events\ValidatePasswordPolicyEvent;

/** Registers the synthetic password-policy event listener. */
class Application extends App implements IBootstrap {
    /** Synthetic application identifier. */
    public const string APP_ID = 'synthetic_password_policy';

    /**
     * Creates the fixture application.
     *
     * @param array<string, mixed> $urlParams Nextcloud URL parameters
     */
    public function __construct(array $urlParams = []) {
        parent::__construct(self::APP_ID, $urlParams);
    }

    /** @param IRegistrationContext $context Nextcloud registration context */
    #[\Override]
    public function register(IRegistrationContext $context): void {
        $context->registerEventListener(ValidatePasswordPolicyEvent::class, PasswordPolicyListener::class);
    }

    /** @param IBootContext $context Nextcloud boot context */
    #[\Override]
    public function boot(IBootContext $context): void {
    }
}
