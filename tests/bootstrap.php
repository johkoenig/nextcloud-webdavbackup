<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

require dirname(__DIR__) . '/vendor/autoload.php';

/*
 * Minimal stand-in for the Nextcloud server class `OC`, which the public API
 * (OCP\Server, OCP\AppFramework\App) references as `\OC::$server`. The real
 * class lives in the private server code and is not part of the nextcloud/ocp
 * package, so unit tests provide this synthetic container boundary themselves
 * (faking stays at the I/O boundary, EG-TST-01). Synthetic data only; nothing
 * here touches a real Nextcloud instance.
 */
if (!class_exists('OC')) {
    class OC {
        /** @var object|null Synthetic server container, set by the tests. */
        public static $server = null;
    }
}
