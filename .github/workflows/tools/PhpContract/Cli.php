<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace WebDAVBackup\Tools\PhpContract;

/**
 * Callable front controller for the parser-based PHP contract CLI.
 *
 * Keeping execution separate from the process exit allows PHPUnit to verify
 * every exit code without shell execution or weakening the Semgrep gate.
 */
final class Cli {
    /**
     * Runs one rule checker and returns the process exit code.
     *
     * @param array<int, string> $arguments CLI arguments including the script name
     * @param resource $stdout Writable stream for success messages
     * @param resource $stderr Writable stream for usage and violation messages
     * @return int 0 for success, 1 for violations, 2 for usage or parser failures
     */
    public static function run(array $arguments, $stdout, $stderr): int {
        $checkers = [
            'COD-10' => new LayerChecker(),
            'COD-11' => new LayoutChecker(),
            'COD-31' => new ReturnTypeChecker(),
            'COD-40' => new ExceptionChecker(),
            'COD-60' => new DocumentationChecker(),
        ];
        $rule = strtoupper((string)($arguments[1] ?? ''));
        $rule = preg_replace('/^EG-/', '', $rule) ?? $rule;
        if (!isset($checkers[$rule])) {
            fwrite($stderr, "Usage: php .github/workflows/tools/check_php_contracts.php <COD-10|COD-11|COD-31|COD-40|COD-60> [repository-root]\n");
            return 2;
        }
        $root = realpath((string)($arguments[2] ?? dirname(__DIR__, 4)));
        if ($root === false) {
            fwrite($stderr, "Repository root does not exist\n");
            return 2;
        }

        try {
            $suite = new FileSuite($root);
            $deviations = new DeviationConfig($root);
            $errors = $checkers[$rule]->check($suite, $deviations);
        } catch (ContractException $exception) {
            fwrite($stderr, 'ERROR: ' . $exception->getMessage() . "\n");
            return 2;
        }

        foreach ($errors as $error) {
            fwrite($stderr, "ERROR: $error\n");
        }
        if ($errors !== []) {
            return 1;
        }
        fwrite($stdout, "PHP contract check passed (EG-$rule).\n");
        return 0;
    }
}
