<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

<!-- SPDX-FileCopyrightText: 2026 WebDAV Backup contributors -->

# Third-party licenses

This inventory records every exact dependency and external source with its license and provenance (EG-LAW-21). Versions are exact pins, revisions, or image
digests. Composer license expressions and source URLs come from `composer.lock`; Python package licenses were verified against the installed distributions.

## Compatibility review (EG-LAW-22)

The product license is `AGPL-3.0-or-later`. No third-party source is vendored except adapted Engineering Guidelines material under MIT, whose attribution and
full notice appear below. Composer and Python packages are installed as separate dependencies; runtimes and test services execute as separate tools or
processes. Psalm and its OSL-3.0 transitive dependency were removed, and the Redis test service remains on the BSD-licensed 7.2 line.

### Compatibility evidence and use boundaries

The human review uses these authoritative references; inclusion in a license list alone does not prove compatibility:

- [GNU: Various Licenses and Comments about Them](https://www.gnu.org/licenses/license-list.html) separates GPL-compatible from GPL-incompatible licenses and
  explains the individual license terms.
- [GNU: Frequently Asked Questions about the GNU Licenses](https://www.gnu.org/licenses/gpl-faq.html) explains combined works, linking, and separate programs.
- [OSI: Licenses](https://opensource.org/licenses) and the [SPDX License List](https://spdx.org/licenses/) identify license names and identifiers, not
  compatibility with AGPL.

| Component or license | Current use | Evidence and review boundary |
|---|---|---|
| MIT, BSD, Apache-2.0, PSF-2.0 | Composer/Python dependencies and adapted Engineering Guidelines source | Review the actual license texts, provenance, and notice obligations; no compatibility claim rests on the inventory alone. |
| AGPL-3.0-only and AGPL-3.0-or-later | Nextcloud server, OCP and Vue components | Both use the AGPLv3 family and the product's or-later grant includes v3; combined-work obligations still require human review. |
| GPL-3.0-or-later | Nextcloud axios, router and localization helper packages | Review the GPLv3/AGPLv3 combined-work boundary and retain the corresponding license notices; no blanket compatibility claim is made. |
| PHP-3.01 | PHP runtime executing the app | GNU lists PHP-3.01 as GPL-incompatible because of derived-product naming restrictions. Do not claim blanket compatibility; assess the runtime/add-on boundary. |
| LGPL-2.1-only | Semgrep as a CI executable | GNU lists LGPL-2.1 as compatible with GPLv2/GPLv3 and permitting linking. No Semgrep source is vendored or linked into the product; confirm the separate-tool boundary. |
| GPL-2.0-only | MariaDB as a test service | GPLv2-only is not generally compatible with AGPLv3 for a combined work. Preserve the separate service/process boundary and have it reviewed. |
| OSL-3.0 | Removed Psalm transitive dependency | GNU lists OSL through 3.0 as GPL-incompatible. No current dependency uses OSL; it is recorded here only as removed-history evidence. |
| Ubuntu / various licenses | CI runner image | No single license expression exists; no compatibility claim is made for the aggregate runner image. |

The GNU FAQ states that merely installing separate programs on one system does not require compatible licenses because this does not combine them into a larger
work. It also explains that shared executables or address spaces can combine programs, while pipes, sockets, and command-line arguments normally connect
separate programs; both the communication mechanism and its semantics matter. Therefore, linking is not a blanket exemption: actual linking or intimate
combination can require compatibility, while a genuine separate-process boundary may make it unnecessary.

These sources are review evidence, not legal advice or automated approval. EG-LAW-22 remains a named human review gate, particularly for PHP-3.01 and
GPL-2.0-only; no blanket compatibility determination is made here.

## Python dependencies

| Dependency | Version | License | Provenance |
|---|---|---|---|
| jsonschema | 4.26.0 | MIT | [PyPI](https://pypi.org/project/jsonschema/4.26.0/) |
| markdown-it-py | 4.4.0 | MIT | [PyPI](https://pypi.org/project/markdown-it-py/4.4.0/) |
| mdformat | 1.0.0 | MIT | [PyPI](https://pypi.org/project/mdformat/1.0.0/) |
| mdformat-frontmatter | 2.3.0 | MIT | [PyPI](https://pypi.org/project/mdformat-frontmatter/2.3.0/) |
| mdformat-gfm | 1.0.0 | MIT | [PyPI](https://pypi.org/project/mdformat-gfm/1.0.0/) |
| mdurl | 0.1.2 | MIT | [PyPI](https://pypi.org/project/mdurl/0.1.2/) |
| mypy | 2.5.0 | MIT AND Apache-2.0 | [PyPI](https://pypi.org/project/mypy/2.5.0/) |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | [PyPI](https://pypi.org/project/packaging/26.4/) |
| pip-audit | 2.10.1 | Apache-2.0 | [PyPI](https://pypi.org/project/pip-audit/2.10.1/) |
| pydoclint | 0.12.1 | MIT | [PyPI](https://pypi.org/project/pydoclint/0.12.1/) |
| pyyaml | 6.0.5 | MIT | [PyPI](https://pypi.org/project/pyyaml/6.0.5/) |
| ruff | 0.17.8 | MIT | [PyPI](https://pypi.org/project/ruff/0.17.8/) |
| semver | 3.2.2 | BSD-3-Clause | [PyPI](https://pypi.org/project/semver/3.2.2/) |
| types-jsonschema | 4.26.0.20261224 | Apache-2.0 | [PyPI](https://pypi.org/project/types-jsonschema/4.26.0.20261224/) |
| types-PyYAML | 6.0.12.20261229 | Apache-2.0 | [PyPI](https://pypi.org/project/types-PyYAML/6.0.12.20261229/) |

## Composer dependencies

| Dependency | Version | License | Provenance |
|---|---|---|---|
| composer/semver | 3.6.2 | MIT | [locked source](https://github.com/composer/semver.git) |
| doctrine/deprecations | 1.2.0 | MIT | [locked source](https://github.com/doctrine/deprecations.git) |
| nextcloud/ocp | dev-stable34 | AGPL-3.0-or-later | [locked source](https://github.com/nextcloud-deps/ocp.git) |
| nikic/php-parser | v5.10.0 | BSD-3-Clause | [locked source](https://github.com/nikic/PHP-Parser.git) |
| phar-io/manifest | 2.0.4 | BSD-3-Clause | [locked source](https://github.com/phar-io/manifest.git) |
| phar-io/version | 3.2.1 | BSD-3-Clause | [locked source](https://github.com/phar-io/version.git) |
| phpdocumentor/reflection-common | 2.2.1 | MIT | [locked source](https://github.com/phpDocumentor/ReflectionCommon.git) |
| phpdocumentor/reflection-docblock | 6.0.3 | MIT | [locked source](https://github.com/phpDocumentor/ReflectionDocBlock.git) |
| phpdocumentor/type-resolver | 2.1.1 | MIT | [locked source](https://github.com/phpDocumentor/TypeResolver.git) |
| phpstan/phpdoc-parser | 2.6.1 | MIT | [locked source](https://github.com/phpstan/phpdoc-parser.git) |
| phpstan/phpstan | 2.4.1 | MIT | [locked source](https://api.github.com/repos/phpstan/phpstan/zipball/bbf7021779e4d878e07921175373886dc8464944) |
| phpstan/phpstan-strict-rules | 2.1.3 | MIT | [locked source](https://github.com/phpstan/phpstan-strict-rules.git) |
| phpunit/php-code-coverage | 12.5.10 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/php-code-coverage.git) |
| phpunit/php-file-iterator | 6.0.2 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/php-file-iterator.git) |
| phpunit/php-invoker | 6.0.0 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/php-invoker.git) |
| phpunit/php-text-template | 5.0.1 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/php-text-template.git) |
| phpunit/php-timer | 8.0.0 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/php-timer.git) |
| phpunit/phpunit | 12.5.50 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/phpunit.git) |
| psr/clock | 1.0.0 | MIT | [locked source](https://github.com/php-fig/clock.git) |
| psr/container | 2.0.2 | MIT | [locked source](https://github.com/php-fig/container.git) |
| psr/event-dispatcher | 1.0.0 | MIT | [locked source](https://github.com/php-fig/event-dispatcher.git) |
| psr/http-client | 1.0.3 | MIT | [locked source](https://github.com/php-fig/http-client.git) |
| psr/http-message | 2.0 | MIT | [locked source](https://github.com/php-fig/http-message.git) |
| psr/log | 3.0.2 | MIT | [locked source](https://github.com/php-fig/log.git) |
| sabre/dav | 4.7.1 | BSD-3-Clause | [locked source](https://github.com/sabre-io/dav.git) |
| sabre/event | 5.1.9 | BSD-3-Clause | [locked source](https://github.com/sabre-io/event.git) |
| sabre/http | 5.1.13 | BSD-3-Clause | [locked source](https://github.com/sabre-io/http.git) |
| sabre/uri | 2.3.4 | BSD-3-Clause | [locked source](https://github.com/sabre-io/uri.git) |
| sabre/vobject | 4.6.1 | BSD-3-Clause | [locked source](https://github.com/sabre-io/vobject.git) |
| sabre/xml | 2.2.11 | BSD-3-Clause | [locked source](https://github.com/sabre-io/xml.git) |
| sebastian/cli-parser | 4.2.1 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/cli-parser.git) |
| sebastian/comparator | 7.1.9 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/comparator.git) |
| sebastian/complexity | 5.0.1 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/complexity.git) |
| sebastian/diff | 7.0.2 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/diff.git) |
| sebastian/environment | 8.1.2 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/environment.git) |
| sebastian/exporter | 7.0.3 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/exporter.git) |
| sebastian/global-state | 8.0.3 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/global-state.git) |
| sebastian/lines-of-code | 4.0.1 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/lines-of-code.git) |
| sebastian/object-enumerator | 7.0.0 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/object-enumerator.git) |
| sebastian/object-reflector | 5.0.0 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/object-reflector.git) |
| sebastian/recursion-context | 7.0.1 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/recursion-context.git) |
| sebastian/type | 6.0.4 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/type.git) |
| sebastian/version | 6.0.2 | BSD-3-Clause | [locked source](https://github.com/sebastianbergmann/version.git) |
| staabm/side-effects-detector | 1.0.5 | MIT | [locked source](https://github.com/staabm/side-effects-detector.git) |
| symfony/deprecation-contracts | v3.8.1 | MIT | [locked source](https://github.com/symfony/deprecation-contracts.git) |
| symfony/polyfill-ctype | v1.37.0 | MIT | [locked source](https://github.com/symfony/polyfill-ctype.git) |
| symfony/polyfill-intl-normalizer | v1.43.0 | MIT | [locked source](https://github.com/symfony/polyfill-intl-normalizer.git) |
| symfony/polyfill-php83 | v1.44.1 | MIT | [locked source](https://github.com/symfony/polyfill-php83.git) |
| symfony/polyfill-php84 | v1.43.0 | MIT | [locked source](https://github.com/symfony/polyfill-php84.git) |
| symfony/polyfill-php85 | v1.44.0 | MIT | [locked source](https://github.com/symfony/polyfill-php85.git) |
| symfony/yaml | v7.4.27 | MIT | [locked source](https://github.com/symfony/yaml.git) |
| theseer/tokenizer | 2.0.1 | BSD-3-Clause | [locked source](https://github.com/theseer/tokenizer.git) |
| webmozart/assert | 2.6.0 | MIT | [locked source](https://github.com/webmozarts/assert.git) |

## npm dependencies

Direct frontend dependencies are listed below; the complete transitive dependency tree and its exact versions are locked in `package-lock.json`.

| Dependency | Version | License | Provenance |
|---|---|---|---|
| @nextcloud/axios | 2.6.0 | GPL-3.0-or-later | [exact package](https://www.npmjs.com/package/@nextcloud/axios/v/2.6.0) |
| @nextcloud/browserslist-config | 3.1.2 | GPL-3.0-or-later | [exact package](https://www.npmjs.com/package/@nextcloud/browserslist-config/v/3.1.2) |
| @nextcloud/eslint-config | 9.1.0 | AGPL-3.0-or-later | [exact package](https://www.npmjs.com/package/@nextcloud/eslint-config/v/9.1.0) |
| @nextcloud/l10n | 3.5.0 | GPL-3.0-or-later | [exact package](https://www.npmjs.com/package/@nextcloud/l10n/v/3.5.0) |
| @nextcloud/router | 3.2.0 | GPL-3.0-or-later | [exact package](https://www.npmjs.com/package/@nextcloud/router/v/3.2.0) |
| @nextcloud/stylelint-config | 3.2.2 | AGPL-3.0-or-later | [exact package](https://www.npmjs.com/package/@nextcloud/stylelint-config/v/3.2.2) |
| @nextcloud/vite-config | 2.5.4 | AGPL-3.0-or-later | [exact package](https://www.npmjs.com/package/@nextcloud/vite-config/v/2.5.4) |
| @nextcloud/vue | 9.15.0 | AGPL-3.0-or-later | [exact package](https://www.npmjs.com/package/@nextcloud/vue/v/9.15.0) |
| @playwright/test | 1.66.1 | Apache-2.0 | [exact package](https://www.npmjs.com/package/@playwright/test/v/1.66.1) |
| eslint | 10.15.0 | MIT | [exact package](https://www.npmjs.com/package/eslint/v/10.15.0) |
| vite | 7.3.8 | MIT | [exact package](https://www.npmjs.com/package/vite/v/7.3.8) |
| vue | 3.5.49 | MIT | [exact package](https://www.npmjs.com/package/vue/v/3.5.49) |

## Workflow, runtime, and test-service sources

| Dependency | Version | License | Provenance |
|---|---|---|---|
| @commitlint/cli | 19.8.1 | MIT | [exact package](https://www.npmjs.com/package/@commitlint/cli/v/19.8.1) |
| actions/checkout | 3d3c42e5aac5ba805825da76410c181273ba90b1 | MIT | [source 1](https://github.com/actions/checkout/tree/3d3c42e5aac5ba805825da76410c181273ba90b1) |
| actions/setup-node | 8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce | MIT | [source 1](https://github.com/actions/setup-node/tree/8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce) |
| actions/setup-python | 6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 | MIT | [source 1](https://github.com/actions/setup-python/tree/6d4fd22b20465ccc0f7354476588e8df7c9ca0e0) |
| actions/upload-artifact | cf430e030ddbb5b0abf93d22962f4752f3646cd9 | MIT | [source 1](https://github.com/actions/upload-artifact/tree/cf430e030ddbb5b0abf93d22962f4752f3646cd9) |
| composer | 2.11.4 | MIT | [source 1](https://github.com/composer/composer/blob/2.11.4/LICENSE) |
| mariadb:11 | sha256:2b25eed044d8a905fc485627cd479a424b44561ae5f5a39b63cc3e89edbb20d8 | GPL-2.0-only | [source 1](https://github.com/MariaDB/mariadb-docker) · [source 2](https://github.com/MariaDB/server/blob/mariadb-11.8.10/COPYING) |
| markdownlint-cli2 | 0.25.0 | MIT | [source 1](https://www.npmjs.com/package/markdownlint-cli2/v/0.25.0) |
| nextcloud/server | stable34 | AGPL-3.0-only | [source 1](https://github.com/nextcloud/server/tree/stable34) |
| nextcloud/server | stable35 | AGPL-3.0-only | [source 1](https://github.com/nextcloud/server/tree/stable35) |
| nextcloud:34-apache | sha256:36d602920e7bea51b323869acfd1ea0293d9813b15496eab8ccbcb5ff21ae441 | AGPL-3.0-only | [source 1](https://github.com/nextcloud/docker) · [source 2](https://github.com/nextcloud/server/blob/stable34/COPYING) |
| nextcloud:35-apache | sha256:5595ae2387a168ecb18f68deb26bd6d18da38e10da689a1b229cc74a231a40cc | AGPL-3.0-only | [source 1](https://github.com/nextcloud/docker) · [source 2](https://github.com/nextcloud/server/blob/stable35/COPYING) |
| node | 22.24.0 | MIT | [source 1](https://github.com/nodejs/node/blob/v22.24.0/LICENSE) |
| node | 24.13.0 | MIT | [source 1](https://github.com/nodejs/node/blob/v24.13.0/LICENSE) |
| php | 8.3.16 | PHP-3.01 | [source 1](https://github.com/php/php-src/blob/PHP-8.3.16/LICENSE) |
| python | 3.12.16 | PSF-2.0 | [source 1](https://github.com/python/cpython/blob/v3.12.16/LICENSE) |
| rclone | 1.76.0 | MIT | [source 1](https://github.com/rclone/rclone/blob/v1.76.0/COPYING) |
| redis:7.2-alpine | sha256:2f66de68111e64c3927859f158f8e666066dae2b97d9f82770a6f37a5aa1c335 | BSD-3-Clause | [source 1](https://github.com/redis/redis/blob/7.2.17/COPYING) · [source 2](https://github.com/redis/docker-library-redis) |
| semgrep | 1.190.0 | LGPL-2.1-only | [source 1](https://github.com/semgrep/semgrep/blob/v1.190.0/LICENSE) |
| shivammathur/setup-php | c91f2a269170e088f7ac26baf75b2ed61772ce8a | MIT | [source 1](https://github.com/shivammathur/setup-php/tree/c91f2a269170e088f7ac26baf75b2ed61772ce8a) |
| ubuntu | 24.04 | Various open-source licenses | [source 1](https://ubuntu.com/licensing) |

## Adapted Engineering Guidelines source

| Dependency | Version | License | Provenance |
|---|---|---|---|
| engineering-guidelines | 3.0.0 | MIT | [exact source](https://github.com/johkoenig/engineering-guidelines/tree/v3.0.0/rules) |

## MIT license notice (Engineering Guidelines)

The adapted files originate from [johkoenig/engineering-guidelines](https://github.com/johkoenig/engineering-guidelines) under MIT. Verbatim copies retain their
original MIT SPDX headers and contributor attribution. Adapted files identify their changes in the surrounding repository documentation.

MIT License

Copyright (c) 2026 The engineering-guidelines contributors

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR
A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN
ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
