<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Dav;

use Sabre\DAV\Exception as DavException;
use Sabre\DAV\Server as SabreServer;
use Sabre\HTTP\Response as SabreResponse;

/**
 * Runs one Sabre request and converts DAV exceptions into HTTP responses.
 *
 * Mirrors the error handling of Sabre's own Server::start() (DAV:error body,
 * status from the exception) without emitting the response directly, so the
 * app framework stays in control of the output.
 *
 * @api Instantiated by the Nextcloud DI container.
 */
final class DavInvoker {
    /**
     * Invokes Sabre and translates every DAV exception at the HTTP trust boundary.
     *
     * @param SabreServer $server Configured Sabre server for the current request
     * @return SabreResponse HTTP response containing either the DAV result or a sanitized error
     * @trust-boundary Broad DavException catches are handled here by status, headers, and a sanitized DAV error body.
     */
    public function invoke(SabreServer $server): SabreResponse {
        $response = new SabreResponse();
        try {
            $server->invokeMethod($server->httpRequest, $response, false);
        } catch (DavException $e) {
            $response->setStatus($e->getHTTPCode());
            if ($e instanceof UnsupportedEncryptedContent) {
                $response->setHeader(UnsupportedEncryptedContent::STATUS_HEADER, UnsupportedEncryptedContent::STATUS_VALUE);
            }
            $response->setHeader('Content-Type', 'application/xml; charset=utf-8');
            $response->setBody($this->errorBody($e));
        } catch (\Throwable $e) {
            error_log('WebDAV backup request failed: ' . $e::class);
            $response->setStatus(500);
            $response->setHeader('Content-Type', 'application/xml; charset=utf-8');
            $response->setBody($this->internalErrorBody());
        }
        return $response;
    }

    /**
     * Builds a sanitized DAV:error XML body for one caught exception.
     *
     * @param DavException $e DAV exception whose public class and safe message are emitted
     * @return string XML error document with escaped exception class and message
     */
    private function errorBody(DavException $e): string {
        return $this->xmlErrorBody($e::class, $this->safeMessage($e));
    }

    /**
     * Builds a sanitized generic error body for a non-DAV exception.
     *
     * @return string XML error document without exception details
     */
    private function internalErrorBody(): string {
        return $this->xmlErrorBody(null, 'Internal server error');
    }

    /**
     * Builds an XML error document with only explicitly safe fields.
     *
     * @param string|null $exceptionClass Public exception class, or null for a generic failure
     * @param string $message Safe public message
     * @return string XML error document
     */
    private function xmlErrorBody(?string $exceptionClass, string $message): string {
        $dom = new \DOMDocument('1.0', 'utf-8');
        $error = $dom->createElementNS('DAV:', 'd:error');
        $error->setAttribute('xmlns:s', SabreServer::NS_SABREDAV);
        $dom->appendChild($error);
        $escape = static fn (string $value): string => htmlspecialchars($value, ENT_NOQUOTES, 'UTF-8');
        if ($exceptionClass !== null) {
            $error->appendChild($dom->createElement('s:exception', $escape($exceptionClass)));
        }
        $error->appendChild($dom->createElement('s:message', $escape($message)));
        return (string)$dom->saveXML();
    }

    /**
     * Returns a safe, generic error message for the response body.
     *
     * Raw exception messages can contain internal filesystem paths, user IDs,
     * or other server internals. Only well-known exception types with
     * intentionally public messages are passed through; everything else gets
     * a generic message derived from the HTTP status code. The collision
     * refusal names both colliding DAV paths on purpose so backup clients can
     * resolve the collision manually (ADR-0012); those paths are part of the
     * public backup tree the authenticated client can already list.
     *
     * @param DavException $e Caught DAV exception evaluated for public message safety
     * @return string Intentionally public message or a generic status-code message
     */
    private function safeMessage(DavException $e): string {
        if ($e instanceof UnsupportedEncryptedContent || $e instanceof CaseInsensitiveNameCollision) {
            return $e->getMessage();
        }
        return match ($e->getHTTPCode()) {
            400 => 'Bad request',
            401 => 'Unauthorized',
            403 => 'Forbidden',
            404 => 'Not found',
            405 => 'Method not allowed',
            409 => 'Conflict',
            412 => 'Precondition failed',
            415 => 'Unsupported media type',
            416 => 'Range not satisfiable',
            423 => 'Locked',
            507 => 'Insufficient storage',
            default => 'Internal server error',
        };
    }
}
