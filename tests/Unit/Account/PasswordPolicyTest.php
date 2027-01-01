<?php

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

declare(strict_types=1);

namespace OCA\WebdavBackup\Tests\Unit\Account;

use OCA\WebdavBackup\Account\PasswordPolicy;
use OCA\WebdavBackup\Account\PasswordPolicyViolationException;
use OCP\EventDispatcher\IEventDispatcher;
use OCP\HintException;
use OCP\Security\Events\ValidatePasswordPolicyEvent;
use PHPUnit\Framework\TestCase;

/** Verifies password-policy validation and boundary handling. */
final class PasswordPolicyTest extends TestCase {
	public function testAcceptsPasswordOfMinimumLength(): void {
		$dispatcher = $this->createStub(IEventDispatcher::class);
		$policy = new PasswordPolicy($dispatcher);
		$policy->validate(str_repeat('a', PasswordPolicy::MIN_LENGTH));
		// No exception means the test passes.
		self::assertTrue(true);
	}

	public function testAcceptsLongerPassword(): void {
		$dispatcher = $this->createStub(IEventDispatcher::class);
		$policy = new PasswordPolicy($dispatcher);
		$policy->validate(str_repeat('a', 64));
		self::assertTrue(true);
	}

	public function testRejectsPasswordShorterThanMinimum(): void {
		$dispatcher = $this->createMock(IEventDispatcher::class);
		$dispatcher->expects(self::never())->method('dispatchTyped');
		$policy = new PasswordPolicy($dispatcher);
		$this->expectException(PasswordPolicyViolationException::class);
		$this->expectExceptionMessage('at least ' . PasswordPolicy::MIN_LENGTH);
		$policy->validate(str_repeat('a', PasswordPolicy::MIN_LENGTH - 1));
	}

	public function testAcceptsMultibytePasswordOfMinimumLength(): void {
		$dispatcher = $this->createStub(IEventDispatcher::class);
		$policy = new PasswordPolicy($dispatcher);
		$policy->validate(str_repeat('ä', PasswordPolicy::MIN_LENGTH));
		self::assertTrue(true);
	}

	public function testRejectsMultibytePasswordShorterThanMinimumInCharacters(): void {
		$dispatcher = $this->createMock(IEventDispatcher::class);
		$dispatcher->expects(self::never())->method('dispatchTyped');
		$policy = new PasswordPolicy($dispatcher);
		$this->expectException(PasswordPolicyViolationException::class);
		$this->expectExceptionMessage('at least ' . PasswordPolicy::MIN_LENGTH);
		$policy->validate(str_repeat('ä', PasswordPolicy::MIN_LENGTH - 1));
	}

	public function testRejectsEmptyPassword(): void {
		$dispatcher = $this->createMock(IEventDispatcher::class);
		$dispatcher->expects(self::never())->method('dispatchTyped');
		$policy = new PasswordPolicy($dispatcher);
		$this->expectException(PasswordPolicyViolationException::class);
		$policy->validate('');
	}

	public function testDispatchesValidatePasswordPolicyEvent(): void {
		$dispatcher = $this->createMock(IEventDispatcher::class);
		$dispatcher->expects(self::once())
			->method('dispatchTyped')
			->with(self::isInstanceOf(ValidatePasswordPolicyEvent::class));
		$policy = new PasswordPolicy($dispatcher);
		$policy->validate(str_repeat('a', PasswordPolicy::MIN_LENGTH));
	}

	public function testHonoursInstancePolicyRejection(): void {
		$dispatcher = $this->createStub(IEventDispatcher::class);
		$dispatcher->method('dispatchTyped')->willThrowException(
			new HintException('weak', 'Password is too weak according to the instance policy.'),
		);
		$policy = new PasswordPolicy($dispatcher);
		$this->expectException(PasswordPolicyViolationException::class);
		$this->expectExceptionMessage('too weak');
		$policy->validate(str_repeat('a', PasswordPolicy::MIN_LENGTH));
	}

	public function testMinLengthIs16(): void {
		self::assertSame(16, PasswordPolicy::MIN_LENGTH);
	}
}
