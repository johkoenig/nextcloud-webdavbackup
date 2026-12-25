<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Auth;

use OCA\WebdavBackup\Auth\BasicAuthParser;
use PHPUnit\Framework\TestCase;

/** Verifies Basic authentication decoding and credential validation. */
final class BasicAuthParserTest extends TestCase {
    /**
     * Parser under test shared by all cases.
     *
     * @var BasicAuthParser
     */
    private BasicAuthParser $parser;

    /** Creates a fresh parser before each test. */
    protected function setUp(): void {
        $this->parser = new BasicAuthParser();
    }

    public function testParsesValidHeader(): void {
        $credentials = $this->parser->parse('Basic ' . base64_encode('backup-handle:s3cret'));
        self::assertNotNull($credentials);
        self::assertSame('backup-handle', $credentials->handle);
        self::assertSame('s3cret', $credentials->password);
    }

    public function testPasswordMayContainColons(): void {
        $credentials = $this->parser->parse('Basic ' . base64_encode('handle:pa:ss'));
        self::assertNotNull($credentials);
        self::assertSame('pa:ss', $credentials->password);
    }

    public function testRejectsOtherSchemes(): void {
        self::assertNull($this->parser->parse('Bearer some-token'));
    }

    public function testRejectsInvalidBase64(): void {
        self::assertNull($this->parser->parse('Basic !!!not-base64!!!'));
    }

    public function testRejectsMissingColon(): void {
        self::assertNull($this->parser->parse('Basic ' . base64_encode('handleonly')));
    }

    public function testRejectsEmptyHandle(): void {
        self::assertNull($this->parser->parse('Basic ' . base64_encode(':password')));
    }
}
