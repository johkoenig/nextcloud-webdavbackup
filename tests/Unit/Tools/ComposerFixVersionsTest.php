<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Tests\Unit\Tools;

/** Exercises Composer advisory fix detection against real Semver constraints. */
final class ComposerFixVersionsTest extends \PHPUnit\Framework\TestCase {
    public function testNewerUnaffectedReleasesAreFixes(): void {
        $result = $this->runHelper([
            '1.0.0',
            '<1.0.1|>=2,<2.4.5',
            '1.0.0',
            '1.0.1',
            '1.1.0',
            '2.4.4',
            '2.4.5',
            '2.5.0',
            '3.0.x-dev',
        ]);
        self::assertSame(0, $result['exit'], $result['output']);
        self::assertSame(['1.0.1', '1.1.0', '2.4.5', '2.5.0'], json_decode($result['output'], true, 512, JSON_THROW_ON_ERROR));
    }

    public function testNoFixedStableReleaseReturnsAnEmptyList(): void {
        $result = $this->runHelper(['1.0.0', '<=2.0.0', '1.0.1', '2.0.0', '2.1.x-dev']);
        self::assertSame(0, $result['exit'], $result['output']);
        self::assertSame([], json_decode($result['output'], true, 512, JSON_THROW_ON_ERROR));
    }

    public function testInvalidConstraintFailsClosed(): void {
        $result = $this->runHelper(['1.0.0', 'not a constraint', '1.0.1']);
        self::assertSame(2, $result['exit']);
        self::assertStringContainsString('cannot evaluate Composer versions', $result['output']);
    }

    public function testMissingArgumentsFailClosed(): void {
        $result = $this->runHelper(['1.0.0']);
        self::assertSame(2, $result['exit']);
        self::assertStringContainsString('usage:', $result['output']);
    }

    /**
     * Evaluates the helper directly with an argument vector.
     *
     * @param list<string> $arguments Helper arguments including the script name
     * @return array{exit: int, output: string} Exit code and output
     */
    private function runHelper(array $arguments): array {
        require_once dirname(__DIR__, 3) . '/.github/workflows/tools/composer_fix_versions.php';
        return evaluateFixVersions(['composer_fix_versions.php', ...$arguments]);
    }
}
