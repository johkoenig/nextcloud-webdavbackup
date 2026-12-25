<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OC\Hooks;

/*
 * Psalm-only stub for the server-internal hook emitter interface, which
 * OCP\Files\IRootFolder extends. The real interface lives in the private
 * server code and is not part of the nextcloud/ocp package. At runtime the
 * unit test bootstrap provides a synthetic stand-in; on a real Nextcloud
 * server the original interface is present.
 */
interface Emitter {
}
