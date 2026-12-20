<?php

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

// WebDAV methods served by the own endpoint: read methods plus the write
// methods that the read-only tree answers with 403.
$verbs = 'OPTIONS|GET|HEAD|PROPFIND|PUT|DELETE|MKCOL|PROPPATCH|COPY|MOVE|LOCK|UNLOCK';

return ['routes' => [
    ['name' => 'dav#handle', 'url' => '/dav', 'verb' => $verbs],
    ['name' => 'dav#handle', 'url' => '/dav/{path}', 'verb' => $verbs, 'requirements' => ['path' => '.+']],
]];
