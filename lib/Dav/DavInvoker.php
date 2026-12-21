<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

namespace OCA\WebdavBackup\Dav;

use Sabre\DAV\Exception as DavException;
use Sabre\DAV\Server as SabreServer;
use Sabre\HTTP\RequestException;
use Sabre\HTTP\Response as SabreResponse;

/**
 * Runs one Sabre request and converts DAV exceptions into HTTP responses.
 *
 * Mirrors the error handling of Sabre's own Server::start() (DAV:error body,
 * status from the exception) without emitting the response directly, so the
 * app framework stays in control of the output.
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class DavInvoker {
    public function invoke(SabreServer $server): SabreResponse {
        $response = new SabreResponse();
        try {
            $server->invokeMethod($server->httpRequest, $response, false);
        } catch (DavException|RequestException $e) {
            $response->setStatus($e instanceof DavException ? $e->getHTTPCode() : 404);
            if ($e instanceof UnsupportedEncryptedContent) {
                $response->setHeader(UnsupportedEncryptedContent::STATUS_HEADER, UnsupportedEncryptedContent::STATUS_VALUE);
            }
            $response->setHeader('Content-Type', 'application/xml; charset=utf-8');
            $response->setBody($this->errorBody($e));
        }
        return $response;
    }

    private function errorBody(\Throwable $e): string {
        $dom = new \DOMDocument('1.0', 'utf-8');
        $error = $dom->createElementNS('DAV:', 'd:error');
        $error->setAttribute('xmlns:s', SabreServer::NS_SABREDAV);
        $dom->appendChild($error);
        $escape = static fn (string $value): string => htmlspecialchars($value, ENT_NOQUOTES, 'UTF-8');
        $error->appendChild($dom->createElement('s:exception', $escape($e::class)));
        $error->appendChild($dom->createElement('s:message', $escape($e->getMessage())));
        return (string)$dom->saveXML();
    }
}
