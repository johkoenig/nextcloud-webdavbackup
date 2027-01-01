<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace WebDAVBackup\Tools\PhpContract;

/** Enforces the approved Nextcloud and pipeline layout contract (EG-COD-11). */
final class LayoutChecker implements Checker {
    /**
     * Required repository paths mapped to whether each must be a directory.
     *
     * @var array<string, bool>
     */
    private const array REQUIRED_PATHS = [
        'appinfo/info.xml' => false,
        'appinfo/routes.php' => false,
        'appinfo/v1/dav.php' => false,
        'lib' => true,
        'lib/AppId.php' => false,
        'lib/AppInfo/Application.php' => false,
        'tests' => true,
        'tests/Unit' => true,
        'tests/Integration' => true,
        '.github/workflows/tools' => true,
        'composer.json' => false,
        'composer.lock' => false,
        'requirements-ci.txt' => false,
        '.eg.yaml' => false,
        'eg-rules.json' => false,
    ];

    /**
     * Checks required paths, PSR-4 mapping, namespaces, and documented layout rationale.
     *
     * @param FileSuite $suite Parsed source file provider
     * @param DeviationConfig $deviations Active owner-approved deviations
     * @return list<string> Sorted layout violations
     */
    public function check(FileSuite $suite, DeviationConfig $deviations): array {
        $errors = [];
        foreach (self::REQUIRED_PATHS as $relative => $directory) {
            $exists = $directory ? is_dir($suite->absolute($relative)) : is_file($suite->absolute($relative));
            if (!$exists) {
                $errors[] = FileSuite::error('EG-COD-11', $relative, 1, 'required layout path is missing');
            }
        }
        $errors = array_merge($errors, $this->checkComposer($suite));
        $errors = array_merge($errors, $this->checkNamespaces($suite));
        $errors = array_merge($errors, $this->checkLayoutRationale($suite));
        $errors = array_values(array_unique($errors));
        sort($errors);
        return $errors;
    }

    /**
     * Validates the documented rationale for framework-layout differences.
     *
     * @param FileSuite $suite Parsed source file provider
     * @return list<string> Layout rationale violations
     */
    private function checkLayoutRationale(FileSuite $suite): array {
        $relative = 'docs/adr/0011-layered-architecture-and-fail-closed-config.md';
        if (!is_file($suite->absolute($relative))) {
            return [FileSuite::error('EG-COD-11', $relative, 1, 'documented layout rationale is missing')];
        }
        $rationale = $suite->source($relative);
        $errors = [];
        foreach (['repository layout contract is explicit', 'product domain namespaces', 'Python pipeline assistants use'] as $phrase) {
            if (!str_contains($rationale, $phrase)) {
                $errors[] = FileSuite::error('EG-COD-11', $relative, 1, 'layout rationale lacks: ' . $phrase);
            }
        }
        return $errors;
    }

    /**
     * Validates the Composer PSR-4 production mapping.
     *
     * @param FileSuite $suite Parsed source file provider
     * @return list<string> Composer mapping violations
     */
    private function checkComposer(FileSuite $suite): array {
        try {
            $composer = json_decode($suite->source('composer.json'), true, 512, JSON_THROW_ON_ERROR);
        } catch (\JsonException $exception) {
            return [FileSuite::error('EG-COD-11', 'composer.json', 1, 'invalid JSON: ' . $exception->getMessage())];
        }
        $mapping = is_array($composer) ? ($composer['autoload']['psr-4'] ?? null) : null;
        if (!is_array($mapping) || ($mapping['OCA\\WebdavBackup\\'] ?? null) !== 'lib/') {
            return [FileSuite::error('EG-COD-11', 'composer.json', 1, 'PSR-4 must map OCA\\WebdavBackup\\ to lib/')];
        }
        return [];
    }

    /**
     * Validates namespace-to-directory mapping and classified product domains.
     *
     * @param FileSuite $suite Parsed source file provider
     * @return list<string> Namespace violations
     */
    private function checkNamespaces(FileSuite $suite): array {
        $errors = [];
        foreach ($suite->files('COD-10') as $relative) {
            if (!str_starts_with($relative, 'lib/')) {
                continue;
            }
            $context = DocblockInspector::context($suite->parse($relative));
            $directory = str_replace('/', '\\', dirname($relative));
            $expected = 'OCA\\WebdavBackup' . ($directory === 'lib' ? '' : '\\' . substr($directory, 4));
            if ($context['namespace'] !== $expected) {
                $errors[] = FileSuite::error('EG-COD-11', $relative, 1, sprintf(
                    'namespace %s does not match expected %s',
                    $context['namespace'] === '' ? '(global)' : $context['namespace'],
                    $expected,
                ));
            }
            $parts = explode('\\', $context['namespace']);
            $namespace = $parts[2] ?? '';
            if ($relative !== 'lib/AppId.php' && !isset(LayerChecker::NAMESPACE_LAYERS[$namespace])) {
                $errors[] = FileSuite::error('EG-COD-11', $relative, 1, 'namespace is not classified in ADR-0011: ' . $namespace);
            }
        }
        return $errors;
    }
}
