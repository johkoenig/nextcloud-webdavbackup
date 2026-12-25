<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

/**
 * Registers the pipeline-local PHP contract classes without changing app autoloading.
 *
 * The CLI and PHPUnit bootstrap load Composer first. This file then loads the
 * shared contract kit and maps the remaining checker classes to this directory.
 */

require_once __DIR__ . '/ContractKit.php';

spl_autoload_register(
    static function (string $class): void {
        $prefix = 'WebDAVBackup\\Tools\\PhpContract\\';
        if (!str_starts_with($class, $prefix)) {
            return;
        }
        $relative = substr($class, strlen($prefix));
        $path = __DIR__ . '/' . str_replace('\\', '/', $relative) . '.php';
        if (is_file($path)) {
            require_once $path;
        }
    },
);
