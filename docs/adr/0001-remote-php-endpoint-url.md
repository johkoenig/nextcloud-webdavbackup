<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# ADR-0001: DAV endpoint served through remote.php instead of an app route

- Status: accepted
- Date: 2026-12-20
- Issue: [#23](https://github.com/johkoenig/nextcloud-webdavbackup/issues/23)

> Note: the endpoint URL stated below was refined to `/remote.php/webdavbackup/dav/` by [ADR-0010](0010-dav-prefix-and-reserved-service-root.md) (#84). This ADR
> remains authoritative for the remote.php-versus-app-route decision.

## Context

The phase 1 spike exposed the read-only WebDAV tree through an app route at `/apps/webdavbackup/dav/`, dispatched by Nextcloud's `index.php` front controller.
On NC 34 and NC 35, valid Basic Auth credentials received HTTP 401 before the controller was reached.

Root cause: `OC::handleRequest()` calls `handleLogin()` before routing. When the request carries an `Authorization: Basic` header, `handleAuthHeaders()` has
already extracted `PHP_AUTH_USER`/`PHP_AUTH_PW` into `$_SERVER`, and `tryBasicAuthLogin()` (lib/private/User/Session.php) attempts to authenticate those
credentials against the Nextcloud user backend. The app-specific backup credentials are not Nextcloud user credentials, so `tryBasicAuthLogin()` throws
`LoginException` ("If credentials were provided, they need to be valid, otherwise we do boom"), which `index.php` converts to HTTP 401. The app controller is
never invoked. This affects every app route alike; it is not specific to this app's code.

## Decision

The endpoint is served through Nextcloud's `remote.php` entry point at `/remote.php/webdavbackup/`, following the same pattern as the built-in DAV endpoint
(`remote.php/dav`). On both supported majors, `remote.php` bootstraps the server without ever calling `OC::handleRequest()`, so the core login handling is
skipped entirely and the app validates the Basic Auth credentials against its own config. The bootstrap path is version-specific:

- **NC 34:** `remote.php` requires `lib/base.php`, which ends with `OC::init()`. This initializes paths, configuration, session, and the server container, but
  never dispatches to `OC::handleRequest()`.
- **NC 35:** `remote.php` calls `OC::boot()` and then `OC::initForRequest()` inside `OC::handleRequests()`. `lib/base.php` is a thin wrapper requiring
  `lib/OC.php`. Again, `OC::handleRequest()` is never called.

The service registration is declared in `appinfo/info.xml` via the `<remote>` section and applied automatically by Nextcloud's installer when `installApp()`
runs. `occ app:enable` calls `installApp()` only when the app is not already enabled (core/Command/App/Enable.php returns early with "already enabled"
otherwise), so the automatic registration covers fresh installations and re-enables after a disable. Instances that already had the app enabled before this
change must register the service explicitly once:

```sh
occ config:app:set core remote_webdavbackup --value="webdavbackup/appinfo/v1/dav.php"
```

This is a one-time migration step for pre-existing spike installations; fresh installations need no manual step.

The old app route `/apps/webdavbackup/dav/` is removed. It never worked (every authenticated request received 401 from the core login handling before routing),
so there is no working behavior to preserve. Requests to the old URL receive the standard Nextcloud 404 response and expose no data.

## Consequences

- The endpoint URL changes from `/apps/webdavbackup/dav/` to `/remote.php/webdavbackup/`. Backup clients must be reconfigured to the new URL.
- The endpoint skips `OC::handleRequest()` and therefore `handleLogin()`: no core user-backend authentication, no login exception handling, no app framework
  middleware (CSRF, CORS, security headers from the app framework). The version-specific bootstrap (`OC::init()` on NC 34, `OC::boot()` + `OC::initForRequest()`
  on NC 35) still initializes session and SameSite cookie protections; the app must not rely on the session for authentication. This matches the threat model of
  the built-in DAV endpoint (`remote.php/dav`), which uses the same bootstrap path.
- The app no longer registers app routes; `appinfo/routes.php` and the app framework controller are removed.
- The full-cycle workflow in PR #18 (issue #15) targets the old URL and needs a follow-up update; it remains open and is not closed by this change.
