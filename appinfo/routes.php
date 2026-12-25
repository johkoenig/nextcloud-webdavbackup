<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

/**
 * Declares the HTTP routes for the settings API.
 *
 * Nextcloud loads this procedural file and registers the returned route map.
 *
 * @return array<string, array<int, array<string, string>>> Route-map envelope
 */
return [
	'routes' => [
		['name' => 'settings#status', 'url' => '/api/v1/settings/status', 'verb' => 'GET'],
		['name' => 'settings#setPassword', 'url' => '/api/v1/settings/password', 'verb' => 'PUT'],
		['name' => 'settings#generatePassword', 'url' => '/api/v1/settings/password/generate', 'verb' => 'POST'],
	],
];
