<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# ADR-0010: DAV tree below a /dav/ prefix with the service root reserved for non-DAV endpoints

- Status: accepted
- Date: 2026-12-22
- Issue: [#84](https://github.com/johkoenig/nextcloud-webdavbackup/issues/84)

## Context

The phase 1 spike serves the read-only WebDAV tree directly at the remote service root `/remote.php/webdavbackup/` (ADR-0001). External backup targets hardcode
the endpoint URL, so renaming the path after the first real consumer is a breaking change. The namespace decision must therefore be made now, before go-live
(roadmap #21/#22). At the same time the app will need non-DAV endpoints under the same remote service (for example `status.php`, a health check, or version
info), which must not collide with the DAV tree.

## Decision

1. **The DAV tree is served below the `/dav/` prefix** at `/remote.php/webdavbackup/dav/`. The prefix is part of the base URI handed to the Sabre server, so all
   DAV paths are unchanged relative to the new base and the `lib/Dav` classes are unaffected.
1. **The service root `/remote.php/webdavbackup/` is reserved for future non-DAV endpoints.** A small router (`OCA\WebdavBackup\Routing\ServiceRouter`) splits
   the raw request path after the existing service-prefix match: paths starting with the `/dav` segment are dispatched to the DAV endpoint, everything else goes
   to a router placeholder that returns 404 for now. Implementing `status.php` or any other non-DAV endpoint is explicitly out of scope.
1. **Un-prefixed DAV paths return 404 immediately.** There is no deprecation window: the app is pre-alpha, no external consumer exists, and keeping the old
   paths alive would preserve an ambiguous namespace. This matches the handling of the removed app route in ADR-0001.
1. **The split happens on the raw, undecoded request path.** Encoded lookalikes of the `/dav` segment (for example `%64%61%76`) do not match and fail closed
   with 404; traversal attempts below `/dav/` (for example `/dav/../`, `%2e%2e`) are rejected by the existing `DavEndpoint` checks with 404.

## Consequences

- Backup clients must use `https://<nextcloud>/remote.php/webdavbackup/dav/`; the user-facing contract in `README.md` and the machine-readable description in
  `appinfo/info.xml` are updated atomically with this decision.
- Every path below `/remote.php/webdavbackup/` without the `/dav/` prefix returns 404 before authentication and exposes no data; write methods on those paths
  are refused with 404 as well, while write methods on DAV paths keep returning 403 after authentication.
- Future non-DAV endpoints are added behind the router placeholder without touching the DAV dispatch.
- ADR-0001 remains authoritative for the remote.php-versus-app-route decision; only its endpoint URL is refined by this ADR.
