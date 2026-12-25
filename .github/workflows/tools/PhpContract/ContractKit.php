<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace WebDAVBackup\Tools\PhpContract;

use DateTimeImmutable;
use PhpParser\Error;
use PhpParser\Node;
use PhpParser\Comment;
use PhpParser\Node\Stmt\GroupUse;
use PhpParser\Node\Stmt\Namespace_;
use PhpParser\Node\Stmt\Use_;
use PhpParser\Node\IntersectionType;
use PhpParser\Node\NullableType;
use PhpParser\Node\UnionType;
use PhpParser\NodeFinder;
use PhpParser\NodeTraverser;
use PhpParser\NodeVisitor\NameResolver;
use PhpParser\Parser;
use PhpParser\ParserFactory;
use phpDocumentor\Reflection\DocBlock;
use phpDocumentor\Reflection\DocBlockFactory;
use RuntimeException;
use Symfony\Component\Yaml\Exception\ParseException;
use Symfony\Component\Yaml\Yaml;

/** Raised when a contract checker cannot read or parse its input. */
final class ContractException extends RuntimeException {
}

/** Common interface for one independently executable EG rule checker. */
interface Checker {
    /**
     * Checks one rule over the selected repository files.
     *
     * @param FileSuite $suite Parsed source file provider
     * @param DeviationConfig $deviations Active owner-approved deviations
     * @return list<string> Formatted violations, empty when the rule passes
     */
    public function check(FileSuite $suite, DeviationConfig $deviations): array;
}

/** Reads active rule and path deviations from the consumer .eg.yaml file. */
final class DeviationConfig {
    /**
     * Parsed consumer configuration used to evaluate deviations.
     *
     * @var array<string, mixed>
     */
    private readonly array $config;

    /**
     * Loads .eg.yaml when present and keeps an empty configuration otherwise.
     *
     * @param string $root Repository root containing .eg.yaml
     * @throws ContractException When the YAML cannot be parsed or has an invalid root
     */
    public function __construct(string $root) {
        $path = rtrim($root, '/\\') . DIRECTORY_SEPARATOR . '.eg.yaml';
        if (!is_file($path)) {
            $this->config = [];
            return;
        }
        try {
            $parsed = Yaml::parseFile($path);
        } catch (ParseException $exception) {
            throw new ContractException('Cannot parse .eg.yaml: ' . $exception->getMessage(), 0, $exception);
        }
        if (!is_array($parsed)) {
            throw new ContractException('.eg.yaml root must be a mapping');
        }
        $this->config = $parsed;
    }

    /**
     * Returns whether an active deviation covers one rule and path.
     *
     * @param string $rule Fully qualified EG rule ID
     * @param string $path Repository-relative path in either slash direction
     * @param DateTimeImmutable|null $today Optional fixed date for deterministic tests
     * @return bool True when status, review date, rule, and optional globs all match
     */
    public function applies(string $rule, string $path, ?DateTimeImmutable $today = null): bool {
        $deviations = $this->config['deviations'] ?? [];
        if (!is_array($deviations)) {
            return false;
        }
        $normalizedPath = $this->normalizePath($path);
        $today ??= new DateTimeImmutable('today');
        foreach ($deviations as $deviation) {
            if (!is_array($deviation) || ($deviation['rule'] ?? null) !== $rule) {
                continue;
            }
            if (!in_array($deviation['status'] ?? null, ['temporary', 'standing'], true)) {
                continue;
            }
            $review = $deviation['review_by'] ?? null;
            if (!is_string($review) || $review < $today->format('Y-m-d')) {
                continue;
            }
            $patterns = $deviation['paths'] ?? [];
            if (!is_array($patterns) || $patterns === []) {
                return true;
            }
            foreach ($patterns as $pattern) {
                if (is_string($pattern) && $this->matches($pattern, $normalizedPath)) {
                    return true;
                }
            }
        }
        return false;
    }

    /**
     * Normalizes a repository path for consistent glob matching.
     *
     * @param string $path Path in either slash direction
     * @return string Normalized relative POSIX path
     */
    private function normalizePath(string $path): string {
        $normalized = ltrim(str_replace('\\', '/', $path), '/');
        while (str_starts_with($normalized, './')) {
            $normalized = substr($normalized, 2);
        }
        return $normalized;
    }

    /**
     * Matches a portable glob without relying on platform fnmatch support.
     *
     * @param string $pattern Glob where ** crosses directories and * does not
     * @param string $path Normalized repository-relative path
     * @return bool True when the complete path matches the glob
     */
    private function matches(string $pattern, string $path): bool {
        $quoted = preg_quote($pattern, '/');
        $quoted = str_replace('\\*\\*', '__DOUBLE_STAR__', $quoted);
        $quoted = str_replace('\\*', '[^/]*', $quoted);
        $quoted = str_replace('__DOUBLE_STAR__', '.*', $quoted);
        return preg_match('/^' . $quoted . '$/', $path) === 1;
    }
}

/** Provides deterministic source selection and name-resolved AST parsing. */
final class FileSuite {
    /**
     * PHP parser configured for the host runtime version.
     *
     * @var Parser
     */
    private readonly Parser $parser;

    /**
     * Creates a source suite rooted at one repository or fixture directory.
     *
     * @param string $root Repository or synthetic fixture root
     */
    public function __construct(
        private readonly string $root,
    ) {
        $this->parser = (new ParserFactory())->createForHostVersion();
    }

    /**
     * Returns the sorted PHP files assigned to one rule.
     *
     * @param string $rule Rule ID selecting production and test scope
     * @return list<string> Repository-relative POSIX file paths
     * @throws ContractException When a required source directory is missing
     */
    public function files(string $rule): array {
        $directories = match ($rule) {
            'COD-10' => ['lib', 'appinfo'],
            'COD-31' => ['lib', 'appinfo', '.github/workflows/tools'],
            'COD-40', 'COD-60' => ['lib', 'appinfo', '.github/workflows/tools', 'tests'],
            default => throw new ContractException('Unsupported file-suite rule: ' . $rule),
        };
        $files = [];
        foreach ($directories as $directory) {
            $absolute = $this->absolute($directory);
            if (!is_dir($absolute)) {
                throw new ContractException('Required source directory is missing: ' . $directory);
            }
            $iterator = new \RecursiveIteratorIterator(
                new \RecursiveDirectoryIterator($absolute, \FilesystemIterator::SKIP_DOTS),
            );
            foreach ($iterator as $file) {
                if ($file->isFile() && $file->getExtension() === 'php') {
                    $files[] = $this->relative($file->getPathname());
                }
            }
        }
        $files = array_values(array_unique($files));
        sort($files);
        return $files;
    }

    /**
     * Parses one source file and resolves names for dependency analysis.
     *
     * @param string $relative Repository-relative PHP file path
     * @return array<int, Node> Name-resolved top-level statements
     * @throws ContractException When the source cannot be read or parsed
     */
    public function parse(string $relative): array {
        try {
            $statements = $this->parser->parse($this->source($relative));
        } catch (Error $exception) {
            throw new ContractException($relative . ': ' . $exception->getMessage(), 0, $exception);
        }
        if ($statements === null) {
            return [];
        }
        $traverser = new NodeTraverser();
        $traverser->addVisitor(new NameResolver());
        return $traverser->traverse($statements);
    }

    /**
     * Reads one UTF-8 source file.
     *
     * @param string $relative Repository-relative PHP file path
     * @return string Complete source content
     * @throws ContractException When the file cannot be read
     */
    public function source(string $relative): string {
        $source = file_get_contents($this->absolute($relative));
        if ($source === false) {
            throw new ContractException('Cannot read source file: ' . $relative);
        }
        return $source;
    }

    /**
     * Converts an absolute path below the suite root to a POSIX relative path.
     *
     * @param string $path Absolute or relative input path
     * @return string Repository-relative POSIX path
     */
    public function relative(string $path): string {
        $root = rtrim(str_replace('\\', '/', $this->root), '/') . '/';
        $normalized = str_replace('\\', '/', $path);
        return str_starts_with($normalized, $root) ? substr($normalized, strlen($root)) : $normalized;
    }

    /**
     * Formats one stable checker finding.
     *
     * @param string $rule Fully qualified EG rule ID
     * @param string $path Repository-relative source path
     * @param int $line One-based source line
     * @param string $message Specific violation description
     * @return string Formatted finding suitable for CI logs
     */
    public static function error(string $rule, string $path, int $line, string $message): string {
        return sprintf('%s:%d: %s %s', $path, $line, $rule, $message);
    }

    /**
     * Resolves a relative path against the suite root.
     *
     * @param string $relative Repository-relative path
     * @return string Absolute platform path
     */
    public function absolute(string $relative): string {
        return rtrim($this->root, '/\\') . DIRECTORY_SEPARATOR . str_replace('/', DIRECTORY_SEPARATOR, $relative);
    }
}

/** Provides robust PHP-Docblock parsing and source-context helpers. */
final class DocblockInspector {
    /**
     * Lazily initialized factory shared by all docblock parsing operations.
     *
     * @var DocBlockFactory|null
     */
    private static ?DocBlockFactory $factory = null;

    /**
     * Parses a PHP doc comment with phpDocumentor.
     *
     * @param Comment|null $comment Source doc comment, if present
     * @return DocBlock|null Parsed docblock, or null when no doc comment exists
     * @throws ContractException When the docblock syntax is invalid
     */
    public static function parse(?Comment $comment): ?DocBlock {
        if ($comment === null) {
            return null;
        }
        self::$factory ??= DocBlockFactory::createInstance();
        try {
            return self::$factory->create($comment->getText());
        } catch (\InvalidArgumentException $exception) {
            throw new ContractException('Invalid PHP docblock: ' . $exception->getMessage(), 0, $exception);
        }
    }

    /**
     * Returns whether a docblock contains behavior text beyond SPDX and tags.
     *
     * @param DocBlock|null $docblock Parsed docblock
     * @return bool True when a useful human-readable description remains
     */
    public static function hasBehavior(?DocBlock $docblock): bool {
        if ($docblock === null) {
            return false;
        }
        $text = $docblock->getSummary() . "\n" . $docblock->getDescription();
        $text = preg_replace('/^\s*SPDX-[^\n]*/m', '', $text) ?? $text;
        $text = preg_replace('/^\s*@[A-Za-z-]+.*$/m', '', $text) ?? $text;
        return trim($text) !== '';
    }

    /**
     * Returns all tags with one name.
     *
     * @param DocBlock $docblock Parsed docblock
     * @param string $name Tag name without @
     * @return array<int, object> Matching tag objects
     */
    public static function tags(DocBlock $docblock, string $name): array {
        return $docblock->getTagsByName($name);
    }

    /**
     * Reads a tag description as plain text.
     *
     * @param object $tag phpDocumentor tag object
     * @return string Rendered description, empty when absent
     */
    public static function description(object $tag): string {
        if (!method_exists($tag, 'getDescription')) {
            return '';
        }
        $description = $tag->getDescription();
        return is_object($description) && method_exists($description, 'render') ? $description->render() : '';
    }

    /**
     * Reads a typed tag value as text.
     *
     * @param object $tag phpDocumentor tag object
     * @return string Rendered type, empty when absent
     */
    public static function type(object $tag): string {
        if (!method_exists($tag, 'getType')) {
            return '';
        }
        $type = $tag->getType();
        return is_object($type) ? (string)$type : '';
    }

    /**
     * Renders any native PHP type node, including nullable and compound types.
     *
     * @param Node|null $type Native type node
     * @return string Rendered native type, empty when absent
     */
    public static function nativeType(?Node $type): string {
        if ($type === null) {
            return '';
        }
        if ($type instanceof NullableType) {
            return '?' . self::nativeType($type->type);
        }
        if ($type instanceof UnionType) {
            return implode('|', array_map(self::nativeType(...), $type->types));
        }
        if ($type instanceof IntersectionType) {
            return implode('&', array_map(self::nativeType(...), $type->types));
        }
        return method_exists($type, 'toString') ? $type->toString() : '';
    }

    /**
     * Extracts the namespace and class-import map from parsed statements.
     *
     * @param array<int, Node> $statements Name-resolved top-level statements
     * @return array{namespace: string, uses: array<string, string>} Namespace and alias map
     */
    public static function context(array $statements): array {
        $finder = new NodeFinder();
        $namespace = '';
        $namespaces = $finder->findInstanceOf($statements, Namespace_::class);
        if ($namespaces !== [] && $namespaces[0]->name !== null) {
            $namespace = $namespaces[0]->name->toString();
        }
        $uses = [];
        foreach ($finder->findInstanceOf($statements, Use_::class) as $use) {
            foreach ($use->uses as $item) {
                $uses[$item->getAlias()->toString()] = $item->name->toString();
            }
        }
        foreach ($finder->findInstanceOf($statements, GroupUse::class) as $group) {
            foreach ($group->uses as $item) {
                $uses[$item->getAlias()->toString()] = $group->prefix->toString() . '\\' . $item->name->toString();
            }
        }
        return ['namespace' => $namespace, 'uses' => $uses];
    }

    /**
     * Resolves a docblock class type against namespace and import context.
     *
     * @param string $type Docblock class or class-like type
     * @param string $namespace Current namespace
     * @param array<string, string> $uses Alias-to-class import map
     * @return string Fully qualified class name without a leading backslash
     */
    public static function resolveClassType(string $type, string $namespace, array $uses): string {
        $type = ltrim(trim($type), '\\');
        if ($type === '') {
            return '';
        }
        $parts = explode('\\', $type);
        $first = $parts[0];
        if (isset($uses[$first])) {
            $parts[0] = $uses[$first];
            return implode('\\', $parts);
        }
        if (count($parts) > 1) {
            return $type;
        }
        return $namespace === '' ? $type : $namespace . '\\' . $type;
    }
}
