<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Dav;

use Sabre\HTTP\Response as SabreResponse;

/**
 * Emits a Sabre HTTP response through PHP's header and output functions.
 *
 * The DAV entry point runs outside the Nextcloud app framework, so there is
 * no framework response object to return. This emitter writes the status
 * line, headers and body directly.
 *
 * Header line construction is a pure function (headerLines) so it stays
 * unit-testable; emit() is the thin side-effecting shell around it.
 *
 * @psalm-api Instantiated by the DAV entry point and its tests.
 */
final class DavResponseEmitter {
    /**
     * Emits status, headers, and body through PHP's output boundary.
     *
     * @param SabreResponse $response Sabre response supplying status, headers, and body
     * @throws ResponseEmissionException When the PHP output stream cannot be opened
     */
    public function emit(SabreResponse $response): void {
        http_response_code($response->getStatus());
        foreach ($this->headerLines($response) as $line) {
            header($line);
        }
        $body = $response->getBody();
        $contentLength = $response->getHeader('Content-Length');
        if (is_resource($body)) {
            if ($contentLength === null) {
                fpassthru($body);
                return;
            }
            $output = fopen('php://output', 'wb');
            if ($output === false) {
                throw new ResponseEmissionException('Could not open the PHP output stream');
            }
            $remaining = (int)$contentLength;
            while ($remaining > 0) {
                $copied = stream_copy_to_stream($body, $output, min($remaining, 4 * 1024 * 1024));
                if ($copied <= 0) {
                    break;
                }
                $remaining -= $copied;
            }
            return;
        }
        if (is_string($body)) {
            echo $contentLength === null ? $body : substr($body, 0, (int)$contentLength);
        }
    }

    /**
     * Builds the raw header lines ("Name: value") from the Sabre response.
     *
     * @param SabreResponse $response Response whose single and multi-value headers are flattened
     * @return list<string> Raw HTTP header lines in their original iteration order
     */
    public function headerLines(SabreResponse $response): array {
        $lines = [];
        /** @var array<array-key, string|array<array-key, string>> $headers */
        $headers = $response->getHeaders();
        foreach ($headers as $name => $value) {
            foreach (is_array($value) ? $value : [$value] as $single) {
                $lines[] = (string)$name . ': ' . $single;
            }
        }
        return $lines;
    }
}
