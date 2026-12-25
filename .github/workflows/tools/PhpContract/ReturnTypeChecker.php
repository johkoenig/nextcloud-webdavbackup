<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace WebDAVBackup\Tools\PhpContract;

use PhpParser\Node;
use PhpParser\Node\Expr\New_;
use PhpParser\Node\Expr\Throw_;
use PhpParser\Node\Stmt\ClassMethod;
use PhpParser\Node\Stmt\Function_;
use PhpParser\NodeFinder;

/** Enforces distinct PHP return and thrown-exception types (EG-COD-31). */
final class ReturnTypeChecker implements Checker {
    /**
     * Native top types that never satisfy the specificity rule alone.
     *
     * @var list<string>
     */
    private const array GENERIC_NATIVE_TYPES = ['mixed', 'object', 'stdclass', 'array', 'iterable', 'callable', 'closure'];

    /**
     * Generic base classes that are not specific exception types.
     *
     * @var list<string>
     */
    private const array GENERIC_EXCEPTIONS = ['exception', 'runtimeexception', 'throwable', 'error', 'sabre\\dav\\exception'];

    /**
     * Checks production return types and explicit exception instantiation.
     *
     * @param FileSuite $suite Parsed source file provider
     * @param DeviationConfig $deviations Active owner-approved deviations
     * @return list<string> Sorted return-type and exception-type violations
     */
    public function check(FileSuite $suite, DeviationConfig $deviations): array {
        $errors = [];
        foreach ($suite->files('COD-31') as $relative) {
            $statements = $suite->parse($relative);
            $finder = new NodeFinder();
            $functions = array_merge(
                $finder->findInstanceOf($statements, ClassMethod::class),
                $finder->findInstanceOf($statements, Function_::class),
            );
            foreach ($functions as $function) {
                $errors = array_merge($errors, $this->checkFunction($function, $relative, $deviations));
            }
            foreach ($finder->findInstanceOf($statements, Throw_::class) as $throw) {
                if (!$throw->expr instanceof New_ || !$throw->expr->class instanceof Node\Name) {
                    continue;
                }
                $class = ltrim($throw->expr->class->toString(), '\\');
                if (in_array(strtolower($class), self::GENERIC_EXCEPTIONS, true)) {
                    $errors[] = FileSuite::error('EG-COD-31', $relative, $throw->getStartLine(), 'generic exception class is not distinct: ' . $class);
                }
            }
        }
        $errors = array_values(array_unique($errors));
        sort($errors);
        return $errors;
    }

    /**
     * Checks one named function or class method, excluding closures.
     *
     * @param ClassMethod|Function_ $function Parsed function-like node
     * @param string $relative Repository-relative source path
     * @param DeviationConfig $deviations Active owner-approved deviations
     * @return list<string> Return-type violations for this function
     */
    private function checkFunction(ClassMethod|Function_ $function, string $relative, DeviationConfig $deviations): array {
        $name = $function->name->toString();
        if (in_array($name, ['__construct', '__destruct'], true)) {
            return [];
        }
        $native = $this->nativeType($function);
        $normalizedNative = strtolower($native);
        if (in_array($normalizedNative, ['mixed', 'object', 'stdclass'], true)) {
            return [FileSuite::error('EG-COD-31', $relative, $function->getStartLine(), $name . ' returns generic native type ' . $native)];
        }
        try {
            $docblock = DocblockInspector::parse($function->getDocComment());
        } catch (ContractException $exception) {
            return [FileSuite::error('EG-COD-31', $relative, $function->getStartLine(), $exception->getMessage())];
        }
        $returnTags = $docblock === null ? [] : DocblockInspector::tags($docblock, 'return');
        $docType = $returnTags === [] ? '' : DocblockInspector::type($returnTags[0]);
        if ($docType !== '' && $this->isGeneric($docType)) {
            return [FileSuite::error('EG-COD-31', $relative, $function->getStartLine(), $name . ' documents generic return type ' . $docType)];
        }
        if (strtolower($docType) === 'resource') {
            if ($name !== 'get' || !$deviations->applies('EG-COD-31', $relative)) {
                return [FileSuite::error('EG-COD-31', $relative, $function->getStartLine(), $name . ' uses resource without the approved Sabre deviation')];
            }
            return [];
        }
        if ($normalizedNative === '' && $docType === '') {
            return [FileSuite::error('EG-COD-31', $relative, $function->getStartLine(), $name . ' has no distinct native or PHPDoc return type')];
        }
        if (in_array($normalizedNative, self::GENERIC_NATIVE_TYPES, true) && $docType === '') {
            return [FileSuite::error('EG-COD-31', $relative, $function->getStartLine(), $name . ' returns bare generic type ' . $native . ' without a precise PHPDoc type')];
        }
        return [];
    }

    /**
     * Reads a native return type as text.
     *
     * @param ClassMethod|Function_ $function Parsed function-like node
     * @return string Native return type, empty when absent
     */
    private function nativeType(ClassMethod|Function_ $function): string {
        return DocblockInspector::nativeType($function->getReturnType());
    }

    /**
     * Returns whether a documented type is a banned top-level generic.
     *
     * @param string $type PHPDoc return type
     * @return bool True for top types and bare generics, false for parameterized types
     */
    private function isGeneric(string $type): bool {
        $normalized = strtolower(preg_replace('/\s+/', '', $type) ?? $type);
        foreach (preg_split('/[|&]/', $normalized) ?: [] as $part) {
            if (in_array($part, self::GENERIC_NATIVE_TYPES, true)) {
                return true;
            }
        }
        return false;
    }
}
