<?php

declare(strict_types=1);

/**
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * SPDX-FileCopyrightText: 2026 WebDAV Backup contributors
 */

namespace OCA\WebdavBackup\Tests\Unit\Account;

use OCA\WebdavBackup\Account\PasswordGenerator;
use OCP\Security\ISecureRandom;
use PHPUnit\Framework\TestCase;

/** Verifies password generation against the configured policy. */
final class PasswordGeneratorTest extends TestCase {
	public function testGeneratesPasswordOfConfiguredLength(): void {
		$random = $this->createStub(ISecureRandom::class);
		$random->method('generate')->willReturnCallback(
			static fn (int $length, string $characters): string => str_repeat('a', $length),
		);
		$generator = new PasswordGenerator($random);
		$password = $generator->generate();
		self::assertSame(PasswordGenerator::LENGTH, strlen($password));
	}

	public function testLengthIs32(): void {
		self::assertSame(32, PasswordGenerator::LENGTH);
	}

	public function testPassesAlphabetWithoutColonToSecureRandom(): void {
		$capturedAlphabet = null;
		$random = $this->createMock(ISecureRandom::class);
		$random->expects(self::once())
			->method('generate')
			->with(
				PasswordGenerator::LENGTH,
				self::callback(static function (string $alphabet) use (&$capturedAlphabet): bool {
					$capturedAlphabet = $alphabet;
					return true;
				}),
			)
			->willReturn(str_repeat('a', PasswordGenerator::LENGTH));
		$generator = new PasswordGenerator($random);
		$generator->generate();
		self::assertNotNull($capturedAlphabet);
		self::assertStringNotContainsString(':', $capturedAlphabet);
	}

	public function testAlphabetContainsUpperLowerAndDigits(): void {
		$capturedAlphabet = null;
		$random = $this->createMock(ISecureRandom::class);
		$random->expects(self::once())
			->method('generate')
			->with(
				self::anything(),
				self::callback(static function (string $alphabet) use (&$capturedAlphabet): bool {
					$capturedAlphabet = $alphabet;
					return true;
				}),
			)
			->willReturn(str_repeat('a', PasswordGenerator::LENGTH));
		$generator = new PasswordGenerator($random);
		$generator->generate();
		self::assertNotNull($capturedAlphabet);
		self::assertStringContainsString('A', $capturedAlphabet);
		self::assertStringContainsString('z', $capturedAlphabet);
		self::assertStringContainsString('0', $capturedAlphabet);
		self::assertStringContainsString('9', $capturedAlphabet);
	}

	public function testGeneratedPasswordNeverContainsColon(): void {
		// Use a real-ish random that picks from the given alphabet.
		$random = new /** Selects random characters from the supplied alphabet. */ class implements ISecureRandom {
			/**
			 * Generates a string by selecting random characters from the alphabet.
			 *
			 * @param int $length Number of characters to generate
			 * @param string $characters Alphabet from which characters are selected
			 * @return string Generated random character sequence
			 */
			public function generate(int $length, string $characters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'): string {
				$result = '';
				for ($i = 0; $i < $length; $i++) {
					$result .= $characters[random_int(0, strlen($characters) - 1)];
				}
				return $result;
			}
		};
		$generator = new PasswordGenerator($random);
		for ($i = 0; $i < 50; $i++) {
			$password = $generator->generate();
			self::assertSame(32, strlen($password));
			self::assertStringNotContainsString(':', $password);
			self::assertMatchesRegularExpression('/^[A-Za-z0-9]+$/', $password);
		}
	}
}
