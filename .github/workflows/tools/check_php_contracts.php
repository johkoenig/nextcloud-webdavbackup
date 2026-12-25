<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

/**
 * Executes one parser-based PHP EG contract checker.
 *
 * Usage: php .github/workflows/tools/check_php_contracts.php <COD-10|COD-11|COD-31|COD-40|COD-60> [repository-root]
 * Exit codes are 0 for success, 1 for rule violations, and 2 for usage or parser failures.
 */

use WebDAVBackup\Tools\PhpContract\Cli;

require_once dirname(__DIR__, 3) . '/vendor/autoload.php';
require_once __DIR__ . '/PhpContract/bootstrap.php';

exit(Cli::run($argv, STDOUT, STDERR));
