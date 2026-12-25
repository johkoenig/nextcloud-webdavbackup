<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace WebDAVBackup\Tools\PhpContract;

use PhpParser\Node;
use PhpParser\Node\Name\FullyQualified;
use PhpParser\Node\Stmt\GroupUse;
use PhpParser\Node\Stmt\Use_;
use PhpParser\NodeFinder;

/** Enforces the ADR-0011 dependency direction for PHP production code (EG-COD-10). */
final class LayerChecker implements Checker {
    /**
     * Adapter and domain namespace-to-layer map for dependency checks.
     *
     * @var array<string, int>
     */
    public const array NAMESPACE_LAYERS = [
        'Manifest' => 2,
        'Account' => 2,
        'Auth' => 2,
        'Dav' => 3,
        'Controller' => 3,
        'Settings' => 3,
        'Routing' => 3,
        'AppInfo' => 3,
    ];

    /**
     * Checks all lib and appinfo dependencies against the approved layer contract.
     *
     * @param FileSuite $suite Parsed source file provider
     * @param DeviationConfig $deviations Active owner-approved deviations
     * @return list<string> Sorted dependency violations
     */
    public function check(FileSuite $suite, DeviationConfig $deviations): array {
        $errors = [];
        foreach ($suite->files('COD-10') as $relative) {
            $source = $this->sourceLayer($relative);
            if ($source === null) {
                $errors[] = FileSuite::error('EG-COD-10', $relative, 1, 'source namespace is not classified in ADR-0011');
                continue;
            }
            $statements = $suite->parse($relative);
            foreach ($this->dependencies($statements) as $line => $names) {
                foreach ($names as $name) {
                    $target = $this->targetLayer($name);
                    if ($target === null) {
                        continue;
                    }
                    $error = $this->dependencyError($relative, $line, $source, $name, $target);
                    if ($error !== null) {
                        $errors[$error] = $error;
                    }
                }
            }
        }
        $errors = array_values($errors);
        sort($errors);
        return $errors;
    }

    /**
     * Collects internal class references with their source lines.
     *
     * @param array<int, Node> $statements Name-resolved top-level statements
     * @return array<int, list<string>> Fully qualified names grouped by line
     */
    private function dependencies(array $statements): array {
        $finder = new NodeFinder();
        $dependencies = [];
        $add = static function (string $name, int $line) use (&$dependencies): void {
            if (str_starts_with($name, 'OCA\\WebdavBackup\\')) {
                $dependencies[$line][] = $name;
            }
        };
        foreach ($finder->findInstanceOf($statements, Use_::class) as $use) {
            foreach ($use->uses as $item) {
                $add($item->name->toString(), $use->getStartLine());
            }
        }
        foreach ($finder->findInstanceOf($statements, GroupUse::class) as $group) {
            foreach ($group->uses as $item) {
                $add($group->prefix->toString() . '\\' . $item->name->toString(), $group->getStartLine());
            }
        }
        foreach ($finder->findInstanceOf($statements, FullyQualified::class) as $name) {
            $add($name->toString(), $name->getStartLine());
        }
        foreach ($dependencies as &$names) {
            $names = array_values(array_unique($names));
        }
        unset($names);
        return $dependencies;
    }

    /**
     * Maps a source file to its layer and adapter or domain namespace.
     *
     * @param string $relative Repository-relative source path
     * @return array{layer: int, namespace: string}|null Layer map or null when unclassified
     */
    private function sourceLayer(string $relative): ?array {
        if (str_starts_with($relative, 'appinfo/')) {
            return ['layer' => 4, 'namespace' => 'Composition'];
        }
        if ($relative === 'lib/AppId.php') {
            return ['layer' => 1, 'namespace' => 'Shared'];
        }
        if ($relative === 'lib/AppInfo/Application.php') {
            return ['layer' => 4, 'namespace' => 'Composition'];
        }
        if (preg_match('#^lib/([^/]+)/#', $relative, $matches) !== 1) {
            return null;
        }
        $namespace = $matches[1];
        return isset(self::NAMESPACE_LAYERS[$namespace])
            ? ['layer' => self::NAMESPACE_LAYERS[$namespace], 'namespace' => $namespace]
            : null;
    }

    /**
     * Maps an internal fully qualified class name to its target layer.
     *
     * @param string $name Fully qualified internal or platform class name
     * @return array{layer: int, namespace: string}|null Target map, or null for platform classes
     */
    private function targetLayer(string $name): ?array {
        $prefix = 'OCA\\WebdavBackup\\';
        if (!str_starts_with($name, $prefix)) {
            return null;
        }
        $relative = substr($name, strlen($prefix));
        if (str_starts_with($relative, 'Tests\\')) {
            return ['layer' => 99, 'namespace' => 'Tests'];
        }
        if ($relative === 'AppId') {
            return ['layer' => 1, 'namespace' => 'Shared'];
        }
        $parts = explode('\\', $relative);
        if ($parts[0] === 'AppInfo' && ($parts[1] ?? null) === 'Application') {
            return ['layer' => 4, 'namespace' => 'Composition'];
        }
        $namespace = $parts[0];
        return isset(self::NAMESPACE_LAYERS[$namespace])
            ? ['layer' => self::NAMESPACE_LAYERS[$namespace], 'namespace' => $namespace]
            : ['layer' => 0, 'namespace' => $namespace];
    }

    /**
     * Evaluates one source-to-target edge against all layer rules.
     *
     * @param string $relative Source file path
     * @param int $line Dependency source line
     * @param array{layer: int, namespace: string} $source Source layer map
     * @param string $name Target fully qualified class name
     * @param array{layer: int, namespace: string} $target Target layer map
     * @return string|null Formatted violation, or null when the edge is allowed
     */
    private function dependencyError(string $relative, int $line, array $source, string $name, array $target): ?string {
        if ($target['layer'] === 99) {
            return FileSuite::error('EG-COD-10', $relative, $line, 'production code must not import tests via ' . $name);
        }
        if ($target['layer'] === 0) {
            return FileSuite::error('EG-COD-10', $relative, $line, 'target namespace is not classified in ADR-0011: ' . $name);
        }
        if ($source['layer'] < $target['layer']) {
            return FileSuite::error('EG-COD-10', $relative, $line, sprintf(
                'upward dependency from L%d to L%d via %s',
                $source['layer'],
                $target['layer'],
                $name,
            ));
        }
        if ($source['layer'] === 3 && $target['layer'] === 3 && $source['namespace'] !== $target['namespace']) {
            return FileSuite::error('EG-COD-10', $relative, $line, 'cross-adapter dependency via ' . $name);
        }
        if ($source['layer'] === 2 && $target['layer'] === 2
            && $source['namespace'] !== $target['namespace']
            && !($source['namespace'] === 'Auth' && $target['namespace'] === 'Account')) {
            return FileSuite::error('EG-COD-10', $relative, $line, 'unapproved domain edge via ' . $name);
        }
        return null;
    }
}
