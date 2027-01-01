<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace WebDAVBackup\Tools\PhpContract;

use PhpParser\Node;
use PhpParser\Node\Expr\New_;
use PhpParser\Node\Expr\Throw_;
use PhpParser\Node\Expr\Variable;
use PhpParser\Comment;
use PhpParser\Node\Stmt\ClassConst;
use PhpParser\Node\Stmt\ClassLike;
use PhpParser\Node\Stmt\ClassMethod;
use PhpParser\Node\Stmt\Function_;
use PhpParser\Node\Stmt\Property;
use PhpParser\NodeAbstract;
use PhpParser\NodeFinder;
use phpDocumentor\Reflection\DocBlock;

/** Enforces complete, useful PHP documentation at every own code level (EG-COD-60). */
final class DocumentationChecker implements Checker {
    /**
     * Checks production and test PHP files for presence and tag completeness.
     *
     * @param FileSuite $suite Parsed source file provider
     * @param DeviationConfig $deviations Active owner-approved deviations
     * @return list<string> Sorted documentation violations
     */
    public function check(FileSuite $suite, DeviationConfig $deviations): array {
        $errors = [];
        $this->checkPackageContract($suite, $errors);
        foreach ($suite->files('COD-60') as $relative) {
            $statements = $suite->parse($relative);
            $context = DocblockInspector::context($statements);
            $finder = new NodeFinder();
            if ($finder->findInstanceOf($statements, ClassLike::class) === []) {
                $this->checkProceduralBehavior($suite, $relative, $errors);
            }
            foreach ($finder->findInstanceOf($statements, ClassLike::class) as $class) {
                $this->document($class, $relative, 'class', false, $errors);
            }
            foreach ($finder->findInstanceOf($statements, Property::class) as $property) {
                $docblock = $this->document($property, $relative, 'property', false, $errors);
                if ($docblock !== null) {
                    $this->requireTypedTag($docblock, 'var', $relative, $property->getStartLine(), 'property', $errors);
                }
            }
            foreach ($finder->findInstanceOf($statements, ClassConst::class) as $constant) {
                $this->document($constant, $relative, 'constant', false, $errors);
            }
            $functions = array_merge(
                $finder->findInstanceOf($statements, ClassMethod::class),
                $finder->findInstanceOf($statements, Function_::class),
            );
            foreach ($functions as $function) {
                $this->checkFunction($function, $relative, $context, $errors);
            }
        }
        $errors = array_values(array_unique($errors));
        sort($errors);
        return $errors;
    }

    /**
     * Checks one named method or function for presence and complete tags.
     *
     * @param ClassMethod|Function_ $function Parsed function node
     * @param string $relative Repository-relative source path
     * @param array{namespace: string, uses: array<string, string>} $context Namespace and imports
     * @param list<string> $errors Collected violations, modified by reference
     */
    private function checkFunction(ClassMethod|Function_ $function, string $relative, array $context, array &$errors): void {
        $name = $function->name->toString();
        $exempt = str_starts_with($relative, 'tests/') && str_starts_with($name, 'test');
        $docblock = $this->document($function, $relative, 'method ' . $name, $exempt, $errors);
        if ($docblock === null) {
            return;
        }
        $this->checkParameters($function, $docblock, $relative, $errors);
        $this->checkReturn($function, $docblock, $relative, $errors);
        $this->checkThrows($function, $docblock, $relative, $context, $errors);
    }

    /**
     * Validates the idiomatic namespace/package documentation contract.
     *
     * @param FileSuite $suite Parsed source file provider
     * @param list<string> $errors Collected violations, modified by reference
     */
    private function checkPackageContract(FileSuite $suite, array &$errors): void {
        $relative = 'docs/adr/0011-layered-architecture-and-fail-closed-config.md';
        if (!is_file($suite->absolute($relative)) || !str_contains($suite->source($relative), 'namespace/package contract')) {
            $errors[] = FileSuite::error('EG-COD-60', $relative, 1, 'namespace/package documentation contract is missing');
        }
    }

    /**
     * Validates every parameter tag, including promoted-property constructor tags.
     *
     * @param ClassMethod|Function_ $function Parsed function node
     * @param DocBlock $docblock Parsed function docblock
     * @param string $relative Repository-relative source path
     * @param list<string> $errors Collected violations, modified by reference
     */
    private function checkParameters(ClassMethod|Function_ $function, DocBlock $docblock, string $relative, array &$errors): void {
        $tags = [];
        foreach (DocblockInspector::tags($docblock, 'param') as $tag) {
            if (method_exists($tag, 'getVariableName')) {
                $tags[(string)$tag->getVariableName()] = $tag;
            }
            if (DocblockInspector::type($tag) === '' || trim(DocblockInspector::description($tag)) === '') {
                $errors[] = FileSuite::error('EG-COD-60', $relative, $function->getStartLine(), 'param tag needs a type and description');
            }
        }
        foreach ($function->getParams() as $param) {
            if (!$param->var instanceof Variable || !is_string($param->var->name)) {
                continue;
            }
            $name = $param->var->name;
            if (!isset($tags[$name])) {
                $errors[] = FileSuite::error('EG-COD-60', $relative, $param->getStartLine(), 'missing @param tag for $' . $name);
            }
        }
    }

    /**
     * Validates return tags except for constructors and native void/never methods.
     *
     * @param ClassMethod|Function_ $function Parsed function node
     * @param DocBlock $docblock Parsed function docblock
     * @param string $relative Repository-relative source path
     * @param list<string> $errors Collected violations, modified by reference
     */
    private function checkReturn(ClassMethod|Function_ $function, DocBlock $docblock, string $relative, array &$errors): void {
        $name = $function->name->toString();
        $tags = DocblockInspector::tags($docblock, 'return');
        if (in_array($name, ['__construct', '__destruct'], true)) {
            if ($tags !== []) {
                $errors[] = FileSuite::error('EG-COD-60', $relative, $function->getStartLine(), $name . ' must not carry an artificial @return tag');
            }
            return;
        }
        foreach ($tags as $tag) {
            if (DocblockInspector::type($tag) === '' || trim(DocblockInspector::description($tag)) === '') {
                $errors[] = FileSuite::error('EG-COD-60', $relative, $function->getStartLine(), 'return tag needs a type and description in ' . $name);
            }
        }
        $native = strtolower(DocblockInspector::nativeType($function->getReturnType()));
        if (!in_array($native, ['void', 'never'], true) && $tags === []) {
            $errors[] = FileSuite::error('EG-COD-60', $relative, $function->getStartLine(), 'missing @return tag in ' . $name);
        }
    }

    /**
     * Validates that every explicitly instantiated throw has a matching @throws tag.
     *
     * @param ClassMethod|Function_ $function Parsed function node
     * @param DocBlock $docblock Parsed function docblock
     * @param string $relative Repository-relative source path
     * @param array{namespace: string, uses: array<string, string>} $context Namespace and imports
     * @param list<string> $errors Collected violations, modified by reference
     */
    private function checkThrows(ClassMethod|Function_ $function, DocBlock $docblock, string $relative, array $context, array &$errors): void {
        $tags = [];
        foreach (DocblockInspector::tags($docblock, 'throws') as $tag) {
            $type = DocblockInspector::resolveClassType(DocblockInspector::type($tag), $context['namespace'], $context['uses']);
            $tags[$type] = $tag;
            if (trim(DocblockInspector::description($tag)) === '') {
                $errors[] = FileSuite::error('EG-COD-60', $relative, $function->getStartLine(), 'throws tag needs a description in ' . $function->name->toString());
            }
        }
        $finder = new NodeFinder();
        $nestedFunctions = array_merge(
            $finder->findInstanceOf($function->getStmts() ?? [], ClassMethod::class),
            $finder->findInstanceOf($function->getStmts() ?? [], Function_::class),
        );
        foreach ($finder->findInstanceOf($function->getStmts() ?? [], Throw_::class) as $throw) {
            foreach ($nestedFunctions as $nestedFunction) {
                if ($throw->getStartLine() >= $nestedFunction->getStartLine() && $throw->getEndLine() <= $nestedFunction->getEndLine()) {
                    continue 2;
                }
            }
            if (!$throw->expr instanceof New_ || !$throw->expr->class instanceof Node\Name) {
                continue;
            }
            $class = ltrim($throw->expr->class->toString(), '\\');
            if (!isset($tags[$class])) {
                $errors[] = FileSuite::error('EG-COD-60', $relative, $throw->getStartLine(), 'missing @throws tag for ' . $class . ' in ' . $function->name->toString());
            }
        }
    }

    /**
     * Parses and validates a node docblock, recording presence and behavior errors.
     *
     * @param NodeAbstract $node Documented source node
     * @param string $relative Repository-relative source path
     * @param string $role Human-readable node role
     * @param bool $exempt Whether presence is exempt for a test method
     * @param list<string> $errors Collected violations, modified by reference
     * @return DocBlock|null Parsed docblock when present and valid
     */
    private function document(NodeAbstract $node, string $relative, string $role, bool $exempt, array &$errors): ?DocBlock {
        try {
            $docblock = DocblockInspector::parse($node->getDocComment());
        } catch (ContractException $exception) {
            $errors[] = FileSuite::error('EG-COD-60', $relative, $node->getStartLine(), $exception->getMessage());
            return null;
        }
        if ($docblock === null) {
            if (!$exempt) {
                $errors[] = FileSuite::error('EG-COD-60', $relative, $node->getStartLine(), 'missing docblock for ' . $role);
            }
            return null;
        }
        if (!DocblockInspector::hasBehavior($docblock)) {
            $errors[] = FileSuite::error('EG-COD-60', $relative, $node->getStartLine(), 'docblock for ' . $role . ' needs useful behavior text');
        }
        return $docblock;
    }

    /**
     * Requires a typed tag such as @var; behavior text is validated separately.
     *
     * @param DocBlock $docblock Parsed node docblock
     * @param string $name Tag name without @
     * @param string $relative Repository-relative source path
     * @param int $line Source line
     * @param string $role Human-readable node role
     * @param list<string> $errors Collected violations, modified by reference
     */
    private function requireTypedTag(DocBlock $docblock, string $name, string $relative, int $line, string $role, array &$errors): void {
        $tags = DocblockInspector::tags($docblock, $name);
        if ($tags === []) {
            $errors[] = FileSuite::error('EG-COD-60', $relative, $line, 'missing @' . $name . ' tag for ' . $role);
            return;
        }
        foreach ($tags as $tag) {
            if (DocblockInspector::type($tag) === '') {
                $errors[] = FileSuite::error('EG-COD-60', $relative, $line, '@' . $name . ' tag for ' . $role . ' needs a type');
            }
        }
    }

    /**
     * Requires useful file-level behavior documentation for procedural PHP files.
     *
     * @param FileSuite $suite Parsed source file provider
     * @param string $relative Repository-relative source path
     * @param list<string> $errors Collected violations, modified by reference
     */
    private function checkProceduralBehavior(FileSuite $suite, string $relative, array &$errors): void {
        foreach (token_get_all($suite->source($relative)) as $token) {
            if (!is_array($token) || $token[0] !== T_DOC_COMMENT) {
                continue;
            }
            try {
                $docblock = DocblockInspector::parse(new Comment($token[1]));
            } catch (ContractException $exception) {
                $errors[] = FileSuite::error('EG-COD-60', $relative, $token[2], $exception->getMessage());
                continue;
            }
            if (DocblockInspector::hasBehavior($docblock)) {
                return;
            }
        }
        $errors[] = FileSuite::error('EG-COD-60', $relative, 1, 'procedural file needs a useful behavior docblock');
    }
}
