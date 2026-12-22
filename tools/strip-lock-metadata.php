<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

/**
 * Strips third-party personal data from composer.lock right after it is
 * generated (pre-public audit, issue #14).
 *
 * Removes, from every locked package, the informational "authors" field
 * (maintainer names and email addresses) and the "support.email" address.
 * This metadata is already public via Packagist, but it is omitted here
 * preventively so that it is never committed to this repository.
 *
 * Safe for the build: "composer install" and "composer validate" rely only on
 * name/version/source/dist/require/autoload and on the content-hash, which is
 * derived from composer.json and not from the lock package metadata. The file
 * is re-encoded with the same flags Composer uses (objects decoded as objects
 * so that {} and [] stay distinct), so the result is byte-identical apart from
 * the removed fields and keeps the original line endings.
 *
 * Wired into composer.json as "post-update-cmd" so the data is never added in
 * the first place instead of being removed manually after every update.
 * Idempotent: safe to run any number of times.
 *
 * Usage: php tools/strip-lock-metadata.php [path-to-composer.lock]
 */
$lockFile = $argv[1] ?? dirname(__DIR__) . '/composer.lock';
if (!is_file($lockFile)) {
    fwrite(STDERR, "composer.lock not found: {$lockFile}\n");
    exit(2);
}

$raw = file_get_contents($lockFile);
$eol = str_contains($raw, "\r\n") ? "\r\n" : "\n";

$data = json_decode($raw, false, 512, JSON_THROW_ON_ERROR);

$removed = 0;
foreach (['packages', 'packages-dev'] as $section) {
    if (!isset($data->{$section}) || !is_array($data->{$section})) {
        continue;
    }
    foreach ($data->{$section} as $package) {
        if (!is_object($package)) {
            continue;
        }
        if (isset($package->authors)) {
            unset($package->authors);
            $removed++;
        }
        if (isset($package->support) && is_object($package->support) && isset($package->support->email)) {
            unset($package->support->email);
            $removed++;
            if (get_object_vars($package->support) === []) {
                unset($package->support);
            }
        }
    }
}

$encoded = json_encode($data, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
$encoded = str_replace("\n", $eol, $encoded) . $eol;

if ($encoded !== $raw) {
    file_put_contents($lockFile, $encoded);
}
echo "strip-lock-metadata: removed {$removed} personal-data field(s) from {$lockFile}\n";
