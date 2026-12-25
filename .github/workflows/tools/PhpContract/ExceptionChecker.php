<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace WebDAVBackup\Tools\PhpContract;

use PhpParser\Node;
use PhpParser\Node\Expr\FuncCall;
use PhpParser\Node\Expr\MethodCall;
use PhpParser\Node\Expr\StaticCall;
use PhpParser\Node\Expr\Throw_;
use PhpParser\Node\Scalar\String_;
use PhpParser\Node\Stmt\Catch_;
use PhpParser\Node\Stmt\ClassMethod;
use PhpParser\Node\Stmt\Continue_;
use PhpParser\Node\Stmt\Function_;
use PhpParser\Node\Stmt\Nop;
use PhpParser\Node\Stmt\Return_;
use PhpParser\NodeFinder;

/** Enforces handled, reported, or re-thrown PHP exceptions (EG-COD-40). */
final class ExceptionChecker implements Checker {
    /**
     * Catch roots that require reporting, rethrow, or a documented boundary.
     *
     * @var list<string>
     */
    private const array BROAD_TYPES = ['exception', 'runtimeexception', 'throwable', 'error', 'sabre\\dav\\exception'];

    /**
     * Checks every production and test catch block for silent exception swallowing.
     *
     * @param FileSuite $suite Parsed source file provider
     * @param DeviationConfig $deviations Active owner-approved deviations
     * @return list<string> Sorted exception-handling violations
     */
    public function check(FileSuite $suite, DeviationConfig $deviations): array {
        $errors = [];
        foreach ($suite->files('COD-40') as $relative) {
            $statements = $suite->parse($relative);
            $finder = new NodeFinder();
            $functions = array_merge(
                $finder->findInstanceOf($statements, ClassMethod::class),
                $finder->findInstanceOf($statements, Function_::class),
            );
            foreach ($finder->findInstanceOf($statements, Catch_::class) as $catch) {
                $error = $this->checkCatch($catch, $functions, $relative);
                if ($error !== null) {
                    $errors[] = $error;
                }
            }
        }
        sort($errors);
        return $errors;
    }

    /**
     * Evaluates one catch block and its enclosing function boundary.
     *
     * @param Catch_ $catch Parsed catch node
     * @param array<int, ClassMethod|Function_> $functions Functions in the same file
     * @param string $relative Repository-relative source path
     * @return string|null Formatted violation, or null when handling is acceptable
     */
    private function checkCatch(Catch_ $catch, array $functions, string $relative): ?string {
        $line = $catch->getStartLine();
        $types = array_map(
            static fn (Node\Name $type): string => strtolower(ltrim($type->toString(), '\\')),
            $catch->types,
        );
        $broad = array_intersect($types, self::BROAD_TYPES) !== [];
        $label = implode('|', $catch->types);
        if ($this->isEmpty($catch->stmts)) {
            return FileSuite::error('EG-COD-40', $relative, $line, 'empty catch for ' . $label);
        }
        if ($this->hasSilentReturn($catch->stmts)) {
            return FileSuite::error('EG-COD-40', $relative, $line, 'catch returns an empty fallback for ' . $label);
        }
        if (!$broad) {
            return null;
        }
        $finder = new NodeFinder();
        if ($finder->findInstanceOf($catch->stmts, Throw_::class) !== [] || $this->hasReportingCall($catch->stmts)) {
            return null;
        }
        $function = $this->functionAt($functions, $line);
        if ($function !== null && $this->hasTrustBoundary($function) && !$this->onlyContinue($catch->stmts)) {
            return null;
        }
        return FileSuite::error('EG-COD-40', $relative, $line, 'broad catch must report, rethrow, or document @trust-boundary: ' . $label);
    }

    /**
     * Returns whether a catch body has no executable statements.
     *
     * @param array<int, Node\Stmt> $statements Catch body statements
     * @return bool True when only comments or nop statements remain
     */
    private function isEmpty(array $statements): bool {
        foreach ($statements as $statement) {
            if (!$statement instanceof Nop) {
                return false;
            }
        }
        return true;
    }

    /**
     * Returns whether a catch body contains only continue statements.
     *
     * @param array<int, Node\Stmt> $statements Catch body statements
     * @return bool True when every executable statement is continue
     */
    private function onlyContinue(array $statements): bool {
        $found = false;
        foreach ($statements as $statement) {
            if ($statement instanceof Nop) {
                continue;
            }
            if (!$statement instanceof Continue_) {
                return false;
            }
            $found = true;
        }
        return $found;
    }

    /**
     * Detects empty, null, false, or empty-string fallback returns.
     *
     * @param array<int, Node\Stmt> $statements Catch body statements
     * @return bool True when a silent fallback is returned
     */
    private function hasSilentReturn(array $statements): bool {
        $finder = new NodeFinder();
        $returns = $finder->findInstanceOf($statements, Return_::class);
        if ($returns === []) {
            return false;
        }
        foreach ($statements as $statement) {
            if (!$statement instanceof Nop && !$statement instanceof Return_) {
                return false;
            }
        }
        foreach ($returns as $return) {
            if ($return->expr === null) {
                return true;
            }
            if ($return->expr instanceof Node\Expr\Array_ && $return->expr->items === []) {
                return true;
            }
            if ($return->expr instanceof String_ && $return->expr->value === '') {
                return true;
            }
            if ($return->expr instanceof Node\Expr\ConstFetch && in_array(strtolower($return->expr->name->toString()), ['null', 'false'], true)) {
                return true;
            }
        }
        return false;
    }

    /**
     * Detects logging or reporting calls in a catch body.
     *
     * @param array<int, Node\Stmt> $statements Catch body statements
     * @return bool True when a reporting call is present
     */
    private function hasReportingCall(array $statements): bool {
        $finder = new NodeFinder();
        $calls = array_merge(
            $finder->findInstanceOf($statements, FuncCall::class),
            $finder->findInstanceOf($statements, MethodCall::class),
            $finder->findInstanceOf($statements, StaticCall::class),
        );
        foreach ($calls as $call) {
            $name = $call->name instanceof Node\Name || $call->name instanceof Node\Identifier
                ? strtolower($call->name->toString())
                : '';
            if (preg_match('/log|logger|report|warning|^error$|notice|debug/', $name) === 1) {
                return true;
            }
        }
        return false;
    }

    /**
     * Finds the innermost named function containing a source line.
     *
     * @param array<int, ClassMethod|Function_> $functions Functions in the file
     * @param int $line Catch source line
     * @return ClassMethod|Function_|null Enclosing function when available
     */
    private function functionAt(array $functions, int $line): ClassMethod|Function_|null {
        foreach ($functions as $function) {
            if ($function->getStartLine() <= $line && $line <= $function->getEndLine()) {
                return $function;
            }
        }
        return null;
    }

    /**
     * Returns whether the enclosing function documents a trust boundary.
     *
     * @param ClassMethod|Function_ $function Enclosing function node
     * @return bool True when the @trust-boundary tag is present
     */
    private function hasTrustBoundary(ClassMethod|Function_ $function): bool {
        $docblock = DocblockInspector::parse($function->getDocComment());
        return $docblock !== null && DocblockInspector::tags($docblock, 'trust-boundary') !== [];
    }
}
