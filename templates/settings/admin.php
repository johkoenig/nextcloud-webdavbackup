<?php

declare(strict_types=1);

/**
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

/** @var array $_ */
?>
<div id="webdavbackup-settings">
	<p><?php p($l->t('Loading…')); ?></p>
</div>
<style>
	#webdavbackup-settings {
		max-width: 600px;
		padding: 16px;
	}
	#webdavbackup-settings .settings-hint {
		color: var(--color-text-maxcontrast);
		margin-bottom: 24px;
	}
	#webdavbackup-settings .account-row {
		display: flex;
		align-items: center;
		gap: 12px;
		margin-bottom: 8px;
	}
	#webdavbackup-settings .account-row label {
		font-weight: bold;
		min-width: 140px;
	}
	#webdavbackup-settings .account-handle {
		font-family: monospace;
		font-size: 1.1em;
	}
	#webdavbackup-settings .account-status.is-set {
		color: var(--color-main-text);
		font-weight: bold;
	}
	#webdavbackup-settings .account-status.is-unset {
		color: var(--color-main-text);
	}
	#webdavbackup-settings .secret-display {
		margin: 16px 0;
		padding: 12px;
		border: 1px solid var(--color-warning);
		border-radius: var(--border-radius-large);
		background: var(--color-background-hover);
	}
	#webdavbackup-settings .secret-warning {
		color: var(--color-main-text);
		font-weight: bold;
		margin-bottom: 8px;
	}
	#webdavbackup-settings .secret-value {
		display: flex;
		align-items: center;
		gap: 8px;
	}
	#webdavbackup-settings .secret-value code {
		flex: 1;
		padding: 8px;
		background: var(--color-background-dark);
		border-radius: var(--border-radius);
		word-break: break-all;
		user-select: all;
	}
	#webdavbackup-settings .password-form {
		margin-top: 24px;
	}
	#webdavbackup-settings .form-row {
		display: flex;
		flex-direction: column;
		gap: 4px;
		margin-bottom: 12px;
	}
	#webdavbackup-settings .form-row label {
		font-weight: bold;
	}
	#webdavbackup-settings .form-row input {
		width: 100%;
		padding: 8px;
	}
	#webdavbackup-settings .form-actions {
		display: flex;
		gap: 8px;
	}
	#webdavbackup-settings .error-message {
		color: var(--color-error);
		margin-top: 12px;
	}
	#webdavbackup-settings .success-message {
		color: var(--color-main-text);
		font-weight: bold;
		margin-top: 12px;
	}
</style>
