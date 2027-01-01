<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# ADR-0011: Layered Nextcloud architecture and fail-closed exposed-home configuration

- Status: accepted
- Deciders: Johannes König (project owner)
- Date: 2026-12-25
- Issue: [#95](https://github.com/johkoenig/nextcloud-webdavbackup/issues/95)

## Context

EG-COD-10 and EG-COD-11 require clear layers and a framework-standard layout. The official Nextcloud [app template](https://github.com/nextcloud/app_template)
establishes `appinfo/`, `lib/AppInfo/`, `lib/Controller/`, and root tests. The [app tutorial](https://github.com/nextcloud/app-tutorial) adds `Service`, `Db`,
and `Migration`; productive apps such as [notes](https://github.com/nextcloud/notes) and [tasks](https://github.com/nextcloud/tasks) confirm that pattern. This
app has no SQL mapper layer, so its product domains must not be renamed into an artificial database structure.

The existing code coupled domain classes to `AppInfo\Application` for the app ID and mixed manifest business logic with Sabre adapters in `lib/Dav`. Invalid
`exposed_home_users` JSON also returned an empty user list, which could make a backup client accept an incomplete tree as successful.

## Decision

1. **Dependencies flow only downward.** Layer 4 contains composition roots (`appinfo/` and the Application bootstrap). Layer 3 contains adapters (`Dav`,
   `Controller`, `Settings`, `Routing`, and `AppInfo`). Layer 2 contains product domains (`Manifest`, `Account`, and `Auth`). Layer 1 contains the shared
   `AppId` contract. Layer 0 contains OCP, Sabre, and PHP platform APIs. Domain code must not import adapters or composition roots, production code must not
   import tests, and cross-adapter dependencies are forbidden. A translator inside the DAV adapter layer may be shared by DAV adapters.
2. **`AppId::VALUE` is the single PHP application-ID value.** `Application::APP_ID` remains as a compatible alias, while `appinfo/info.xml` remains the
   authoritative external identifier. An integration test compares all three values.
3. **Manifest business logic lives in `lib/Manifest`.** `ManifestGenerator`, exposed-home configuration parsing, and domain exceptions belong to that namespace.
   Sabre nodes and collections remain DAV adapters. `ManifestErrorTranslator` converts domain exceptions at the DAV boundary; domain code has no Sabre import.
4. **Encryption and encoding contracts are preserved.** Domain encryption refusal becomes the existing 403 `UnsupportedEncryptedContent` response with
   `X-WebDAV-Backup-Status: unsupported-encryption`. Encoding failures become Sabre `Forbidden` responses. An unopenable Nextcloud file stream becomes the
   specific `FileContentUnavailable` DAV error and is sanitized to HTTP 500 at the invocation boundary. Manifest field order, formatting, O(1) metadata, and
   per-node memoization remain governed by ADR-0008 and ADR-0009.
5. **Invalid exposed-home configuration fails closed with HTTP 500.** A missing or empty value and an empty JSON list are valid and expose no user homes.
   Malformed JSON, non-list JSON, and non-string or empty entries throw `InvalidExposedHomeUsersConfig`. The DAV adapter translates that exception to the
   specific `InvalidExposedHomeUsersConfiguration` DAV error with HTTP 500 and a sanitized message. No backup entries or parser details are returned. Every
   valid-configuration acceptance check continues to forbid 5xx; the invalid-configuration test is a separate explicit negative control.
6. **The repository layout contract is explicit.** Nextcloud uses `appinfo/`, PSR-4 `lib/`, root `tests/`, and `composer.json`, with product domain namespaces
   instead of artificial `Service` or `Db` directories. Python pipeline assistants use `.github/workflows/tools/`, `tests/pipeline/`, and `requirements-ci.txt`.
   Their tests are optional and, when present, live exclusively in `tests/pipeline/`; no test module lives below `.github`. The owner explicitly approved this
   optionality and removal of the reference implementation's central tool-test job as a documented reference-implementation deviation. Python is the default for
   pipeline helpers. PHP remains only in `check_php_contracts.php` and `PhpContract/` for AST contracts using `nikic/php-parser`, and in
   `composer_fix_versions.php` for Composer constraint semantics using `composer/semver`; no general-purpose PHP pipeline helper is introduced.
7. **PHP documentation uses idiomatic complete forms.** Every own class, method, constant, and property has a useful docblock. Parameters, non-void returns, and
   explicit throws carry complete tags. Promoted properties are documented by constructor `@param` tags. This ADR is the namespace/package contract instead of
   artificial package docblocks; procedural entry points carry behavior docblocks. Only `test*` methods are exempt from docblock presence.
8. **Accompanying code is excluded from productive-code contracts.** Pipeline assistants are repository-local automation, not distributable product source; they
   are exempt from the PHP layer map and the productive-code coverage denominator. Their layout and static contracts remain enforced, while their optional tests
   are confined to `tests/pipeline/`. PHP `lib/` is the complete productive source scope for the 80% coverage floor, with tests, CI definitions, and generated
   code explicitly excluded.

## Consequences

- The external manifest format and encryption behavior do not change. Invalid exposed-home configuration is an intentional pre-alpha DAV contract change: it now
  returns HTTP 500 instead of an incomplete successful tree.
- README, unit tests, the real-HTTP negative control, the changelog, and the architecture overview are updated atomically with this decision.
- Parser-based EG gates enforce the layer map, return and exception types, exception handling, documentation, and layout in their exclusive owning jobs in
  `eg-pipeline.yml`. The gates read the documented layout, package, and accompanying-code contracts from this ADR instead of duplicating exceptions. The
  ownership matrix permits only the reference-required DEV-50 aggregates and the separately justified blocking/non-blocking DEV-31 metadata checks to be shared.

## Alternatives considered

- Keeping the existing coarse namespaces was rejected because `Dav` mixed adapter and domain responsibilities and domain classes imported the AppInfo
  composition root.
- Returning HTTP 403 for invalid server configuration was rejected because it misclassifies a server-side configuration defect as a client authorization failure
  merely to satisfy an existing test expectation.
- Silently returning an empty user list was rejected because it can produce a successful but incomplete backup.
- A consumer-local rule catalog was rejected as a duplicate source of truth. `.eg.yaml` and its upstream version tag are authoritative; with `deviations: []` no
  local rule catalog is needed, and any future deviation fails closed as unknown.
