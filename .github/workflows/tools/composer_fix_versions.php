<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

/**
 * Lists stable releases newer than the locked version that are outside an advisory constraint.
 *
 * Usage: php .github/workflows/tools/composer_fix_versions.php <current-version> <affected-constraint> [version ...]
 */

use Composer\Semver\Comparator;
use Composer\Semver\Semver;

require dirname(__DIR__, 3) . '/vendor/autoload.php';

/**
 * Evaluates stable fixed releases and reports invalid input without a stack trace.
 *
 * @param list<string> $arguments CLI arguments including the script name
 * @return array{exit: int, output: string} Exit code and output for the CLI wrapper
 * @trust-boundary CLI input and exception messages are handled at this boundary.
 */
function evaluateFixVersions(array $arguments): array {
    if (count($arguments) < 3) {
        return ['exit' => 2, 'output' => "usage: composer_fix_versions.php <current-version> <affected-constraint> [version ...]\n"];
    }
    $fixed = [];
    try {
        foreach (array_slice($arguments, 3) as $version) {
            if (stripos($version, 'dev') !== false) {
                continue;
            }
            if (Comparator::greaterThan($version, $arguments[1]) && !Semver::satisfies($version, $arguments[2])) {
                $fixed[] = $version;
            }
        }
        return ['exit' => 0, 'output' => json_encode($fixed, JSON_THROW_ON_ERROR) . "\n"];
    } catch (\Throwable $error) {
        return ['exit' => 2, 'output' => 'cannot evaluate Composer versions: ' . $error->getMessage() . "\n"];
    }
}

if (realpath($_SERVER['SCRIPT_FILENAME'] ?? '') === __FILE__) {
    $result = evaluateFixVersions($argv);
    fwrite($result['exit'] === 0 ? STDOUT : STDERR, $result['output']);
    exit($result['exit']);
}
