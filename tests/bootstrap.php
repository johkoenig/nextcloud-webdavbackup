<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OC\Hooks {
    /**
     * Minimal stand-in for the server-internal hook emitter interface, which
     * OCP\Files\IRootFolder extends. The real interface lives in the private
     * server code and is not part of the nextcloud/ocp package, so unit tests
     * provide this synthetic boundary themselves (faking stays at the I/O
     * boundary, EG-COD-50). Synthetic data only; nothing here touches a real
     * Nextcloud instance.
     */
    if (!interface_exists(Emitter::class)) {
        /**
         * Synthetic hook emitter boundary used when the server interface is absent.
         */
        interface Emitter {
        }
    }
}

namespace OCA\Files\Service {
    /**
     * Minimal stand-in for the files app service that the unit tests mock. The
     * real class lives in the files app and is not part of the nextcloud/ocp
     * package, so unit tests provide this synthetic boundary themselves (faking
     * stays at the I/O boundary, EG-COD-50). Only the method the settings
     * controller calls is declared; integration tests use the real class.
     * Synthetic data only; nothing here touches a real Nextcloud instance.
     */
    if (!class_exists(SettingsService::class)) {
        /**
         * Synthetic files-settings boundary used by the settings controller.
         */
        class SettingsService {
            /**
             * Whether Nextcloud enforces Windows-compatible filenames.
             *
             * @return bool True when Windows-compatible filenames are enforced
             */
            public function hasFilesWindowsSupport(): bool {
                return false;
            }
        }
    }
}

namespace {
    require dirname(__DIR__) . '/vendor/autoload.php';

    /**
     * Minimal stand-in for the Nextcloud server class `OC`, which the public API
     * (OCP\Server, OCP\AppFramework\App) references as `\OC::$server`. The real
     * class lives in the private server code and is not part of the nextcloud/ocp
     * package, so unit tests provide this synthetic container boundary themselves
     * (faking stays at the I/O boundary, EG-COD-50). Synthetic data only; nothing
     * here touches a real Nextcloud instance.
     */
    if (!class_exists('OC')) {
        /**
         * Synthetic server container boundary used by the public OCP API.
         */
        class OC {
            /**
             * Synthetic server container, set by the tests.
             *
             * @var object|null
             */
            public static $server = null;
        }
    }
}
