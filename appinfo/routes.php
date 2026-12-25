<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

return [
	'routes' => [
		['name' => 'settings#status', 'url' => '/api/v1/settings/status', 'verb' => 'GET'],
		['name' => 'settings#setPassword', 'url' => '/api/v1/settings/password', 'verb' => 'PUT'],
		['name' => 'settings#generatePassword', 'url' => '/api/v1/settings/password/generate', 'verb' => 'POST'],
	],
];
