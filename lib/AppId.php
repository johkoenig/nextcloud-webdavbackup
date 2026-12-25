<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup;

/**
 * Shared application identifier for every application layer.
 *
 * The machine-readable appinfo/info.xml document remains the authoritative
 * external identifier. This class gives PHP domain and adapter code one
 * dependency-neutral value without importing the AppInfo composition root.
 */
final class AppId {
    /** The Nextcloud application ID used in configuration and URL contracts. */
    public const string VALUE = 'webdavbackup';
}
