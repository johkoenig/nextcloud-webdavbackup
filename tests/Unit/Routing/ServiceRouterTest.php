<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Tests\Unit\Routing;

use OCA\WebdavBackup\Routing\ServiceRouter;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

final class ServiceRouterTest extends TestCase {
    private const BASE_URI = '/remote.php/webdavbackup/';

    /**
     * @return array<string, array{string, string, array{kind: 'dav', path: string, baseUri: string}|array{kind: 'not-found'}}>
     */
    public static function routes(): array {
        return [
            'dav root with trailing slash' => [
                '/remote.php/webdavbackup/dav/',
                self::BASE_URI,
                ['kind' => 'dav', 'path' => '/', 'baseUri' => '/remote.php/webdavbackup/dav/'],
            ],
            'dav root without trailing slash' => [
                '/remote.php/webdavbackup/dav',
                self::BASE_URI,
                ['kind' => 'dav', 'path' => '/', 'baseUri' => '/remote.php/webdavbackup/dav/'],
            ],
            'nested dav path keeps the raw remainder' => [
                '/remote.php/webdavbackup/dav/files/alice/data/documents/readme.txt',
                self::BASE_URI,
                ['kind' => 'dav', 'path' => '/files/alice/data/documents/readme.txt', 'baseUri' => '/remote.php/webdavbackup/dav/'],
            ],
            'base uri without trailing slash' => [
                '/remote.php/webdavbackup/dav/files/',
                '/remote.php/webdavbackup',
                ['kind' => 'dav', 'path' => '/files/', 'baseUri' => '/remote.php/webdavbackup/dav/'],
            ],
            'traversal below dav is passed through undecoded' => [
                '/remote.php/webdavbackup/dav/../files/alice/data/hello.txt',
                self::BASE_URI,
                ['kind' => 'dav', 'path' => '/../files/alice/data/hello.txt', 'baseUri' => '/remote.php/webdavbackup/dav/'],
            ],
            'encoded traversal below dav is passed through undecoded' => [
                '/remote.php/webdavbackup/dav/%2e%2e/outside.txt',
                self::BASE_URI,
                ['kind' => 'dav', 'path' => '/%2e%2e/outside.txt', 'baseUri' => '/remote.php/webdavbackup/dav/'],
            ],
            'service root with trailing slash is reserved' => [
                '/remote.php/webdavbackup/',
                self::BASE_URI,
                ['kind' => 'not-found'],
            ],
            'service root without trailing slash is reserved' => [
                '/remote.php/webdavbackup',
                self::BASE_URI,
                ['kind' => 'not-found'],
            ],
            'unprefixed files collection is reserved' => [
                '/remote.php/webdavbackup/files/',
                self::BASE_URI,
                ['kind' => 'not-found'],
            ],
            'unprefixed file path is reserved' => [
                '/remote.php/webdavbackup/files/alice/data/documents/readme.txt',
                self::BASE_URI,
                ['kind' => 'not-found'],
            ],
            'unprefixed global manifest is reserved' => [
                '/remote.php/webdavbackup/manifest.json',
                self::BASE_URI,
                ['kind' => 'not-found'],
            ],
            'old user-centric path is reserved' => [
                '/remote.php/webdavbackup/alice/documents/readme.txt',
                self::BASE_URI,
                ['kind' => 'not-found'],
            ],
            'future non-dav endpoint is reserved' => [
                '/remote.php/webdavbackup/status.php',
                self::BASE_URI,
                ['kind' => 'not-found'],
            ],
            'lookalike segment does not match the dav prefix' => [
                '/remote.php/webdavbackup/davious/',
                self::BASE_URI,
                ['kind' => 'not-found'],
            ],
            'encoded lookalike segment does not match the dav prefix' => [
                '/remote.php/webdavbackup/%64%61%76/files/',
                self::BASE_URI,
                ['kind' => 'not-found'],
            ],
            'encoded slash inside the prefix does not match' => [
                '/remote.php/webdavbackup/dav%2ffiles/',
                self::BASE_URI,
                ['kind' => 'not-found'],
            ],
            'path outside the service root' => [
                '/remote.php/dav/files/',
                self::BASE_URI,
                ['kind' => 'not-found'],
            ],
            'empty path' => [
                '',
                self::BASE_URI,
                ['kind' => 'not-found'],
            ],
        ];
    }

    /**
     * @param array{kind: 'dav', path: string, baseUri: string}|array{kind: 'not-found'} $expected
     */
    #[DataProvider('routes')]
    public function testRoute(string $rawPath, string $baseUri, array $expected): void {
        self::assertSame($expected, (new ServiceRouter())->route($rawPath, $baseUri));
    }
}
