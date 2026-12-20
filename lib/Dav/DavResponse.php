<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Dav;

use OCP\AppFramework\Http;
use OCP\AppFramework\Http\Response;
use Sabre\HTTP\Response as SabreResponse;

/**
 * Adapts a Sabre HTTP response to a Nextcloud app framework response.
 *
 * @extends Response<Http::STATUS_*, array<string, mixed>>
 * @psalm-api Returned by the DAV controller.
 */
final class DavResponse extends Response {
    public function __construct(private readonly SabreResponse $sabreResponse) {
        /** @psalm-suppress ArgumentTypeCoercion Sabre status codes are valid HTTP status codes by construction. */
        parent::__construct($sabreResponse->getStatus());
        /** @var array<array-key, string|array<array-key, string>> $headers */
        $headers = $sabreResponse->getHeaders();
        foreach ($headers as $name => $value) {
            foreach (is_array($value) ? $value : [$value] as $single) {
                $this->addHeader((string)$name, $single);
            }
        }
    }

    #[\Override]
    public function render(): string {
        $body = $this->sabreResponse->getBody();
        if (is_resource($body)) {
            $contents = stream_get_contents($body);
            return $contents === false ? '' : $contents;
        }
        return is_string($body) ? $body : '';
    }
}
