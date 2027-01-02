<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\Synthetic_Password_Policy\Listener;

use OCP\EventDispatcher\Event;
use OCP\EventDispatcher\IEventListener;
use OCP\HintException;
use OCP\Security\Events\ValidatePasswordPolicyEvent;

/** Rejects one explicitly synthetic password through the real event API. */
class PasswordPolicyListener implements IEventListener {
    /** @param Event $event Dispatched Nextcloud event */
    #[\Override]
    public function handle(Event $event): void {
        if (
            $event instanceof ValidatePasswordPolicyEvent
            && str_contains($event->getPassword(), 'synthetic-policy-rejected')
        ) {
            throw new HintException(
                'Synthetic policy rejection.',
                'The synthetic instance policy rejected this password.',
            );
        }
    }
}
