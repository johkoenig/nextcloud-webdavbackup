<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Settings;

use OCP\IL10N;
use OCP\IURLGenerator;
use OCP\Settings\IIconSection;

/**
 * Admin settings section for the WebDAV Backup app (issue #91).
 *
 * @psalm-api Instantiated by the Nextcloud DI container.
 */
final class AdminSection implements IIconSection {
	public function __construct(
		private readonly IL10N $l10n,
		private readonly IURLGenerator $urlGenerator,
	) {
	}

	#[\Override]
	public function getID(): string {
		return 'webdavbackup';
	}

	#[\Override]
	public function getName(): string {
		return $this->l10n->t('WebDAV Backup');
	}

	#[\Override]
	public function getPriority(): int {
		return 75;
	}

	#[\Override]
	public function getIcon(): string {
		return $this->urlGenerator->imagePath('webdavbackup', 'app.svg');
	}
}
