<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Tools;

require_once dirname(__DIR__, 3) . '/.github/workflows/tools/PhpContract/bootstrap.php';

use WebDAVBackup\Tools\PhpContract\Checker;
use WebDAVBackup\Tools\PhpContract\DeviationConfig;
use WebDAVBackup\Tools\PhpContract\Cli;
use WebDAVBackup\Tools\PhpContract\DocumentationChecker;
use WebDAVBackup\Tools\PhpContract\ExceptionChecker;
use WebDAVBackup\Tools\PhpContract\FileSuite;
use WebDAVBackup\Tools\PhpContract\LayerChecker;
use WebDAVBackup\Tools\PhpContract\LayoutChecker;
use WebDAVBackup\Tools\PhpContract\ReturnTypeChecker;

/**
 * Exercises every PHP contract checker against synthetic positive and negative fixtures.
 */
final class PhpContractTest extends \PHPUnit\Framework\TestCase {
    /**
     * Temporary synthetic repository root for the current test.
     *
     * @var string
     */
    private string $root;

    /** Creates an empty temporary repository for each test. */
    protected function setUp(): void {
        $this->root = sys_get_temp_dir() . '/webdavbackup-contract-' . bin2hex(random_bytes(8));
        self::assertTrue(mkdir($this->root, 0777, true));
    }

    /** Recursively removes the temporary repository after each test. */
    protected function tearDown(): void {
        $this->removeDirectory($this->root);
    }

    public function testLayerRejectsUpwardDependency(): void {
        $this->writeScope('COD-10', 'lib/Manifest/Domain.php', '<?php namespace OCA\WebdavBackup\Manifest; use OCA\WebdavBackup\Dav\ManifestNode;');
        $errors = $this->errors(new LayerChecker());
        self::assertStringContainsString('upward dependency from L2 to L3', implode("\n", $errors));
    }

    public function testLayerRejectsCrossAdapterDependency(): void {
        $this->writeScope('COD-10', 'lib/Dav/Local.php', '<?php namespace OCA\WebdavBackup\Dav; use OCA\WebdavBackup\Controller\SettingsController;');
        $errors = $this->errors(new LayerChecker());
        self::assertStringContainsString('cross-adapter dependency', implode("\n", $errors));
    }

    public function testLayerRejectsUnapprovedDomainEdge(): void {
        $this->writeScope('COD-10', 'lib/Manifest/Domain.php', '<?php namespace OCA\WebdavBackup\Manifest; use OCA\WebdavBackup\Account\BackupAccount;');
        $errors = $this->errors(new LayerChecker());
        self::assertStringContainsString('unapproved domain edge', implode("\n", $errors));
    }

    public function testLayerAllowsApprovedDomainAndAdapterEdges(): void {
        $this->writeScope('COD-10', 'lib/Auth/Local.php', '<?php namespace OCA\WebdavBackup\Auth; use OCA\WebdavBackup\Account\BackupAccount; use OCA\WebdavBackup\AppId;');
        $this->write('lib/Dav/Local.php', '<?php namespace OCA\WebdavBackup\Dav; use OCA\WebdavBackup\Manifest\ManifestGenerator;');
        self::assertSame([], $this->errors(new LayerChecker()));
    }

    public function testLayerRejectsProductionTestImportAndUnclassifiedSource(): void {
        $this->writeScope('COD-10', 'lib/Dav/Local.php', '<?php namespace OCA\WebdavBackup\Dav; use OCA\WebdavBackup\Tests\Unit\ExampleTest;');
        $this->write('lib/Unknown/Local.php', '<?php namespace OCA\WebdavBackup\Unknown;');
        $errors = implode("\n", $this->errors(new LayerChecker()));
        self::assertStringContainsString('production code must not import tests', $errors);
        self::assertStringContainsString('source namespace is not classified', $errors);
    }

    public function testLayoutAcceptsCompleteApprovedRepository(): void {
        $this->writeValidLayout();
        self::assertSame([], $this->errors(new LayoutChecker()));
    }

    public function testLayoutRejectsMissingPathAndWrongNamespace(): void {
        $this->writeValidLayout();
        unlink($this->root . '/composer.lock');
        $this->write('lib/AppInfo/Application.php', '<?php namespace Wrong;');
        $errors = implode("\n", $this->errors(new LayoutChecker()));
        self::assertStringContainsString('composer.lock:1: EG-COD-11 required layout path is missing', $errors);
        self::assertStringContainsString('namespace Wrong does not match expected', $errors);
    }

    public function testLayoutRequiresDeviationForDomainAndFlatPython(): void {
        $this->writeValidLayout();
        $this->write('.eg.yaml', "deviations: []\n");
        $this->write('lib/Manifest/Domain.php', '<?php namespace OCA\WebdavBackup\Manifest;');
        $errors = implode("\n", $this->errors(new LayoutChecker()));
        self::assertStringContainsString('product domain layout requires an active approved deviation', $errors);
        self::assertStringContainsString('flat Python layout requires an active approved deviation', $errors);
        $this->writeDeviations('EG-COD-11', ['requirements-ci.txt', 'lib/**']);
        self::assertSame([], $this->errors(new LayoutChecker()));
    }

    public function testReturnTypesRejectGenericAndMissingTypes(): void {
        $this->writeScope('COD-31', 'lib/Dav/Example.php', '<?php final class Example { public function a(): mixed {} public function b(): array {} public function c() {} }');
        $errors = implode("\n", $this->errors(new ReturnTypeChecker()));
        self::assertStringContainsString('a returns generic native type mixed', $errors);
        self::assertStringContainsString('b returns bare generic type array', $errors);
        self::assertStringContainsString('c has no distinct native or PHPDoc return type', $errors);
    }

    public function testReturnTypesAcceptParameterizedDocblock(): void {
        $source = <<<'PHP'
<?php
final class Example {
    /** @return array<string, int> Synthetic values. */
    public function values(): array {
        return [];
    }
}
PHP;
        $this->writeScope('COD-31', 'lib/Dav/Example.php', $source);
        self::assertSame([], $this->errors(new ReturnTypeChecker()));
    }

    public function testResourceReturnRequiresExactApprovedDeviation(): void {
        $source = <<<'PHP'
<?php
final class Example {
    /** @return resource Synthetic stream. */
    public function get() {
        return fopen('php://memory', 'r');
    }
}
PHP;
        $this->writeScope('COD-31', 'lib/Dav/HomeFileNode.php', $source);
        self::assertStringContainsString('resource without the approved Sabre deviation', implode("\n", $this->errors(new ReturnTypeChecker())));
        $this->writeDeviations('EG-COD-31', ['lib/Dav/HomeFileNode.php']);
        self::assertSame([], $this->errors(new ReturnTypeChecker()));
    }

    public function testReturnTypesRejectGenericThrownException(): void {
        $this->writeScope('COD-31', 'lib/Dav/Example.php', '<?php final class Example { public function run(): void { throw new \RuntimeException("x"); } }');
        self::assertStringContainsString('generic exception class is not distinct', implode("\n", $this->errors(new ReturnTypeChecker())));
    }

    public function testExceptionsRejectEmptyAndSilentFallbackCatches(): void {
        $source = <<<'PHP'
<?php
final class Example {
    public function emptyCatch(): void {
        try {
            work();
        } catch (\DomainException $exception) {
        }
    }
    public function fallback(): array {
        try {
            work();
        } catch (\DomainException $exception) {
            return [];
        }
    }
}
PHP;
        $this->writeScope('COD-40', 'lib/Dav/Example.php', $source);
        $errors = implode("\n", $this->errors(new ExceptionChecker()));
        self::assertStringContainsString('empty catch for DomainException', $errors);
        self::assertStringContainsString('catch returns an empty fallback for DomainException', $errors);
    }

    public function testExceptionsAllowNarrowHandledReportedAndRethrownCatches(): void {
        $source = <<<'PHP'
<?php
final class Example {
    public function narrow(): string {
        try {
            work();
        } catch (\DomainException $exception) {
            return 'handled';
        }
    }
    public function reported(): void {
        try {
            work();
        } catch (\RuntimeException $exception) {
            error_log($exception->getMessage());
        }
    }
    public function rethrow(): void {
        try {
            work();
        } catch (\RuntimeException $exception) {
            throw $exception;
        }
    }
}
PHP;
        $this->writeScope('COD-40', 'lib/Dav/Example.php', $source);
        self::assertSame([], $this->errors(new ExceptionChecker()));
    }

    public function testExceptionsRequireTrustBoundaryForBroadHandledCatch(): void {
        $source = <<<'PHP'
<?php
final class Example {
    public function handled(): string {
        try {
            work();
        } catch (\RuntimeException $exception) {
            return 'handled';
        }
    }
    /** @trust-boundary Synthetic boundary with handled failure. */
    public function boundary(): string {
        try {
            work();
        } catch (\RuntimeException $exception) {
            return 'handled';
        }
    }
}
PHP;
        $this->writeScope('COD-40', 'lib/Dav/Example.php', $source);
        $errors = $this->errors(new ExceptionChecker());
        self::assertCount(1, $errors);
        self::assertStringContainsString('broad catch must report, rethrow, or document @trust-boundary', $errors[0]);
        self::assertStringContainsString(':6:', $errors[0]);
    }

    public function testDocumentationRejectsMissingTags(): void {
        $source = <<<'PHP'
<?php
/** Documents the fixture class. */
final class Example {
    /** Runs the fixture. */
    public function run(string $value): string {
        throw new DomainException('x');
    }
}
PHP;
        $this->writeScope('COD-60', 'lib/Example.php', $source);
        $errors = implode("\n", $this->errors(new DocumentationChecker()));
        self::assertStringContainsString('missing @param tag for $value', $errors);
        self::assertStringContainsString('missing @return tag in run', $errors);
        self::assertStringContainsString('missing @throws tag for DomainException in run', $errors);
    }

    public function testDocumentationExemptsOnlyTestMethodPresence(): void {
        $source = <<<'PHP'
<?php
/** Documents the fixture test class. */
final class ExampleTest {
    public function testBehavior(): void {
    }
    private function helper(): void {
    }
}
PHP;
        $this->writeScope('COD-60', 'tests/ExampleTest.php', $source);
        $errors = $this->errors(new DocumentationChecker());
        self::assertCount(1, $errors);
        self::assertStringContainsString('missing docblock for method helper', $errors[0]);
        self::assertStringNotContainsString('testBehavior', $errors[0]);
    }

    public function testDocumentationRequiresPropertyVarAndConstantBehavior(): void {
        $source = <<<'PHP'
<?php
/** Documents the fixture class. */
final class Example {
    /** Synthetic constant. */
    private const string VALUE = 'x';
    /** Synthetic value. */
    private string $value = 'x';
}
PHP;
        $this->writeScope('COD-60', 'lib/Example.php', $source);
        $errors = $this->errors(new DocumentationChecker());
        self::assertCount(1, $errors);
        self::assertStringContainsString('missing @var tag for property', $errors[0]);
    }

    public function testDocumentationRequiresPromotedPropertyDeviation(): void {
        $source = <<<'PHP'
<?php
/** Documents the fixture class. */
final class Example {
    /**
     * Captures the synthetic value.
     *
     * @param string $value Synthetic constructor value
     */
    public function __construct(private readonly string $value) {
    }
}
PHP;
        $this->writeScope('COD-60', 'lib/Example.php', $source);
        self::assertStringContainsString('promoted property $value requires an active constructor-@param deviation', implode("\n", $this->errors(new DocumentationChecker())));
        $this->writeDeviations('EG-COD-60', ['lib/**', 'appinfo/**', '.github/workflows/tools/**', 'tests/**']);
        self::assertSame([], $this->errors(new DocumentationChecker()));
    }

    public function testDocumentationIncludesAnonymousClassesWithoutOuterThrowLeak(): void {
        $source = <<<'PHP'
<?php
/** Documents the outer fixture class. */
final class Example {
    /** Installs the synthetic anonymous collaborator. */
    public function setUp(): void {
        $object = new /** Documents the anonymous collaborator. */ class {
            /**
             * Runs and fails explicitly.
             *
             * @throws DomainException When the synthetic failure is triggered
             */
            public function run(): void {
                throw new DomainException('x');
            }
        };
    }
}
PHP;
        $this->writeScope('COD-60', 'lib/Example.php', $source);
        self::assertSame([], $this->errors(new DocumentationChecker()));
    }

    public function testDocumentationRejectsUndocumentedAnonymousClassAndProceduralFile(): void {
        $this->writeScope('COD-60', 'lib/Example.php', '<?php $object = new class { public function run(): void {} };');
        $errors = implode("\n", $this->errors(new DocumentationChecker()));
        self::assertStringContainsString('missing docblock for class', $errors);
        self::assertStringContainsString('missing docblock for method run', $errors);
        $this->write('appinfo/v1/dav.php', '<?php\n$value = 1;\n');
        self::assertStringContainsString('procedural file needs a useful behavior docblock', implode("\n", $this->errors(new DocumentationChecker())));
    }

    public function testCliExitCodesCoverUsageViolationsParserFailuresAndSuccess(): void {
        self::assertSame(2, $this->runCli([])['exit']);
        self::assertSame(2, $this->runCli(['COD-10', $this->root . '/missing'])['exit']);
        $this->writeScope('COD-31', 'lib/Dav/Example.php', '<?php final class Example { public function value(): mixed {} }');
        $violation = $this->runCli(['COD-31', $this->root]);
        self::assertSame(1, $violation['exit']);
        self::assertStringContainsString('EG-COD-31', $violation['output']);
        $this->write('lib/Dav/Example.php', '<?php final class {');
        self::assertSame(2, $this->runCli(['COD-31', $this->root])['exit']);
        $this->write('lib/Dav/Example.php', '<?php final class Example { public function value(): string { return "x"; } }');
        $success = $this->runCli(['EG-COD-31', $this->root]);
        self::assertSame(0, $success['exit'], $success['output']);
        self::assertStringContainsString('PHP contract check passed (EG-COD-31)', $success['output']);
    }

    /**
     * Runs one checker against the current synthetic repository.
     *
     * @param Checker $checker Contract checker to execute
     * @return list<string> Formatted rule violations
     */
    private function errors(Checker $checker): array {
        return $checker->check(new FileSuite($this->root), new DeviationConfig($this->root));
    }

    /**
     * Writes one source file and all additional scopes required by a rule.
     *
     * @param string $rule Rule whose file suite determines the required scopes
     * @param string $sourceRelative Repository-relative source path
     * @param string $source PHP source content
     */
    private function writeScope(string $rule, string $sourceRelative, string $source): void {
        $this->directory('lib');
        $placeholders = match ($rule) {
            'COD-10' => ['appinfo/v1/dav.php'],
            'COD-31' => ['appinfo/v1/dav.php', '.github/workflows/tools/tool.php'],
            'COD-40', 'COD-60' => ['appinfo/v1/dav.php', '.github/workflows/tools/tool.php', 'tests/PlaceholderTest.php'],
            default => [],
        };
        foreach ($placeholders as $placeholder) {
            $this->write($placeholder, "<?php\n\n/** Synthetic procedural fixture with documented behavior. */\n");
        }
        $this->write($sourceRelative, $source);
    }

    /**
     * Writes a complete minimal repository satisfying the layout contract.
     */
    private function writeValidLayout(): void {
        $this->write('appinfo/info.xml', '<info/>');
        $this->write('appinfo/routes.php', '<?php');
        $this->write('appinfo/v1/dav.php', '<?php');
        $this->write('lib/AppId.php', '<?php namespace OCA\WebdavBackup;');
        $this->write('lib/AppInfo/Application.php', '<?php namespace OCA\WebdavBackup\AppInfo;');
        $this->directory('tests/Unit');
        $this->directory('tests/Integration');
        $this->directory('.github/workflows/tools');
        $this->write('composer.json', '{"autoload":{"psr-4":{"OCA\\\\WebdavBackup\\\\":"lib/"}}}');
        $this->write('composer.lock', '{}');
        $this->write('requirements-ci.txt', '');
        $this->write('eg-rules.json', '{}');
        $this->writeDeviations('EG-COD-11', ['requirements-ci.txt']);
    }

    /**
     * Writes active standing deviations for one rule and its approved paths.
     *
     * @param string $rule Fully qualified EG rule ID
     * @param list<string> $paths Repository-relative path globs
     */
    private function writeDeviations(string $rule, array $paths): void {
        $lines = ['deviations:', '  - rule: ' . $rule, '    status: standing', '    review_by: "2999-01-01"', '    paths:'];
        foreach ($paths as $path) {
            $lines[] = '      - "' . $path . '"';
        }
        $this->write('.eg.yaml', implode("\n", $lines) . "\n");
    }

    /**
     * Writes one synthetic file, creating its parent directories.
     *
     * @param string $relative Repository-relative file path
     * @param string $contents File content
     */
    private function write(string $relative, string $contents): void {
        $path = $this->root . '/' . $relative;
        $parent = dirname($path);
        if (!is_dir($parent)) {
            self::assertTrue(mkdir($parent, 0777, true));
        }
        self::assertNotFalse(file_put_contents($path, $contents));
    }

    /**
     * Creates one directory in the synthetic repository.
     *
     * @param string $relative Repository-relative directory path
     */
    private function directory(string $relative): void {
        $path = $this->root . '/' . $relative;
        if (!is_dir($path)) {
            self::assertTrue(mkdir($path, 0777, true));
        }
    }

    /**
     * Invokes the PHP contract front controller and captures its result.
     *
     * @param list<string> $arguments CLI arguments after the script path
     * @return array{exit: int, output: string} Exit code and combined output
     */
    private function runCli(array $arguments): array {
        $stdout = fopen('php://memory', 'r+');
        $stderr = fopen('php://memory', 'r+');
        self::assertIsResource($stdout);
        self::assertIsResource($stderr);
        $exit = Cli::run(['check_php_contracts.php', ...$arguments], $stdout, $stderr);
        rewind($stdout);
        rewind($stderr);
        $output = (string)stream_get_contents($stdout) . (string)stream_get_contents($stderr);
        fclose($stdout);
        fclose($stderr);
        return ['exit' => $exit, 'output' => $output];
    }

    /**
     * Recursively removes a synthetic directory tree.
     *
     * @param string $root Absolute directory root to remove
     */
    private function removeDirectory(string $root): void {
        if (!is_dir($root)) {
            return;
        }
        $iterator = new \RecursiveIteratorIterator(
            new \RecursiveDirectoryIterator($root, \FilesystemIterator::SKIP_DOTS),
            \RecursiveIteratorIterator::CHILD_FIRST,
        );
        foreach ($iterator as $file) {
            if ($file->isDir()) {
                rmdir($file->getPathname());
            } else {
                unlink($file->getPathname());
            }
        }
        rmdir($root);
    }
}
