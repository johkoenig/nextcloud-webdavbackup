<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Dav;

use OCA\WebdavBackup\Manifest\ExposedHomeUsers;
use OCA\WebdavBackup\Manifest\InvalidExposedHomeUsersConfig;
use OCA\WebdavBackup\Manifest\ManifestEncodingException;
use OCA\WebdavBackup\Manifest\ManifestGenerator;
use OCA\WebdavBackup\Manifest\UnsupportedEncryption;
use OCP\Files\Folder;
use Sabre\DAV\Exception\Forbidden;

/**
 * Translates manifest domain failures into the public Sabre DAV contract.
 *
 * Domain classes remain independent of Sabre. This adapter preserves the 403
 * unsupported-encryption response and maps invalid exposed-home configuration
 * to a sanitized HTTP 500 instead of returning an incomplete backup tree.
 */
final class ManifestErrorTranslator {
    /**
     * Generates the global manifest or translates its encoding failure.
     *
     * @param ManifestGenerator $generator Domain manifest generator
     * @param list<string> $appIds Technical application IDs included in the manifest
     * @return string Encoded global manifest JSON
     * @throws Forbidden When the manifest payload cannot be encoded
     */
    public static function global(ManifestGenerator $generator, array $appIds): string {
        try {
            return $generator->generateGlobal($appIds);
        } catch (ManifestEncodingException $exception) {
            throw self::encodingFailure($exception);
        }
    }

    /**
     * Generates one application manifest or translates domain failures.
     *
     * @param ManifestGenerator $generator Domain manifest generator
     * @param string $appId Technical application ID included in the manifest
     * @param array<string, Folder> $userFolders User IDs mapped to Nextcloud folders
     * @return string Encoded application manifest JSON
     * @throws UnsupportedEncryptedContent When per-user encryption makes metadata unsafe
     * @throws Forbidden When the manifest payload cannot be encoded
     */
    public static function app(ManifestGenerator $generator, string $appId, array $userFolders): string {
        try {
            return $generator->generateApp($appId, $userFolders);
        } catch (UnsupportedEncryption $exception) {
            throw new UnsupportedEncryptedContent($exception);
        } catch (ManifestEncodingException $exception) {
            throw self::encodingFailure($exception);
        }
    }

    /**
     * Generates one user manifest or translates domain failures.
     *
     * @param ManifestGenerator $generator Domain manifest generator
     * @param string $uid Nextcloud user ID included in the manifest
     * @param Folder $folder Nextcloud folder supplying O(1) metadata
     * @return string Encoded user manifest JSON
     * @throws UnsupportedEncryptedContent When per-user encryption makes metadata unsafe
     * @throws Forbidden When the manifest payload cannot be encoded
     */
    public static function user(ManifestGenerator $generator, string $uid, Folder $folder): string {
        try {
            return $generator->generateUser($uid, $folder);
        } catch (UnsupportedEncryption $exception) {
            throw new UnsupportedEncryptedContent($exception);
        } catch (ManifestEncodingException $exception) {
            throw self::encodingFailure($exception);
        }
    }

    /**
     * Returns exposed user IDs or fails the request with HTTP 500.
     *
     * @param ExposedHomeUsers $exposedHomeUsers Validating configuration reader
     * @return list<string> Validated Nextcloud user IDs
     * @throws InvalidExposedHomeUsersConfiguration When the exposed-home configuration is invalid
     */
    public static function exposedHomeUserIds(ExposedHomeUsers $exposedHomeUsers): array {
        try {
            return $exposedHomeUsers->ids();
        } catch (InvalidExposedHomeUsersConfig $exception) {
            throw new InvalidExposedHomeUsersConfiguration($exception);
        }
    }

    /**
     * Converts a domain encoding failure into Sabre's forbidden response.
     *
     * @param ManifestEncodingException $exception Domain encoding failure
     * @return Forbidden Sabre exception with the domain cause preserved
     */
    private static function encodingFailure(ManifestEncodingException $exception): Forbidden {
        return new Forbidden('Could not encode manifest JSON', 0, $exception);
    }
}
