<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Auth;

use OCA\WebdavBackup\Auth\AuthorizationHeaderReader;
use PHPUnit\Framework\TestCase;

/** Verifies authorization-header extraction and malformed-input handling. */
final class AuthorizationHeaderReaderTest extends TestCase {
    /**
     * Original server superglobal preserved for test isolation.
     *
     * @var array<string, mixed>
     */
    private array $serverBackup;

    /** Clears authentication server variables before each test. */
    protected function setUp(): void {
        $this->serverBackup = $_SERVER;
        unset(
            $_SERVER['HTTP_AUTHORIZATION'],
            $_SERVER['REDIRECT_HTTP_AUTHORIZATION'],
            $_SERVER['PHP_AUTH_USER'],
            $_SERVER['PHP_AUTH_PW'],
        );
    }

    /** Restores the original server superglobal after each test. */
    protected function tearDown(): void {
        $_SERVER = $this->serverBackup;
    }

    public function testReturnsEmptyStringWhenNoHeaderIsPresent(): void {
        self::assertSame('', (new AuthorizationHeaderReader())->read());
    }

    public function testReadsHttpAuthorization(): void {
        $_SERVER['HTTP_AUTHORIZATION'] = 'Basic ' . base64_encode('handle:s3cret');
        self::assertSame('Basic ' . base64_encode('handle:s3cret'), (new AuthorizationHeaderReader())->read());
    }

    public function testReadsRedirectHttpAuthorization(): void {
        $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] = 'Basic ' . base64_encode('handle:s3cret');
        self::assertSame('Basic ' . base64_encode('handle:s3cret'), (new AuthorizationHeaderReader())->read());
    }

    public function testIgnoresNonStandardHttpXAuthorization(): void {
        $_SERVER['HTTP_XAUTHORIZATION'] = 'Basic ' . base64_encode('handle:s3cret');
        self::assertSame('', (new AuthorizationHeaderReader())->read());
    }

    public function testPrefersHttpAuthorizationOverRedirect(): void {
        $_SERVER['HTTP_AUTHORIZATION'] = 'Basic ' . base64_encode('first:one');
        $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] = 'Basic ' . base64_encode('second:two');
        self::assertSame('Basic ' . base64_encode('first:one'), (new AuthorizationHeaderReader())->read());
    }

    public function testFallsBackToPhpAuthUserAndPassword(): void {
        $_SERVER['PHP_AUTH_USER'] = 'handle';
        $_SERVER['PHP_AUTH_PW'] = 's3cret';
        self::assertSame('Basic ' . base64_encode('handle:s3cret'), (new AuthorizationHeaderReader())->read());
    }

    public function testPhpAuthUserWithoutPasswordYieldsEmptyPassword(): void {
        $_SERVER['PHP_AUTH_USER'] = 'handle';
        unset($_SERVER['PHP_AUTH_PW']);
        self::assertSame('Basic ' . base64_encode('handle:'), (new AuthorizationHeaderReader())->read());
    }

    public function testIgnoresNonStringServerValues(): void {
        $_SERVER['HTTP_AUTHORIZATION'] = 42;
        self::assertSame('', (new AuthorizationHeaderReader())->read());
    }
}
