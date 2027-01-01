# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors
"""Tests for .github/workflows/tools/check_pii.py (EG-SEC-11). Synthetic data only."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import check_pii as pii


class ExemptionTests(unittest.TestCase):
    """Pragmas and AI attribution exempt lines from the PII scan."""

    def test_allow_pragma_exempts_line(self) -> None:
        self.assertTrue(
            pii.line_is_exempt("token = 'x'  # pii-scan: allow (synthetic fixture)")
        )

    def test_ai_attribution_exempts_line(self) -> None:
        line = "Co-Authored-By: Mistral Vibe <vibe@mistral.ai>"
        self.assertTrue(pii.line_is_exempt(line))

    def test_plain_line_is_not_exempt(self) -> None:
        self.assertFalse(pii.line_is_exempt("just some prose without markers"))


class SyntheticEmailTests(unittest.TestCase):
    """Example domains and noreply addresses count as synthetic."""

    def test_example_domain_is_synthetic(self) -> None:
        self.assertTrue(pii.email_is_synthetic("test@example.com"))

    def test_github_noreply_is_synthetic(self) -> None:
        self.assertTrue(pii.email_is_synthetic("12345+maxm@users.noreply.github.com"))

    def test_invalid_tld_is_synthetic(self) -> None:
        self.assertTrue(pii.email_is_synthetic("user@mail.invalid"))

    def test_real_domain_is_not_synthetic(self) -> None:
        self.assertFalse(
            pii.email_is_synthetic("real.person@company.com")  # pii-scan: allow (synthetic fixture)
        )


class PhoneTests(unittest.TestCase):
    """Phone candidates need a plausible digit count."""

    def test_plausible_phone_is_real(self) -> None:
        self.assertTrue(
            pii.phone_is_real("+49 171 2345678")  # pii-scan: allow (synthetic fixture)
        )

    def test_too_few_digits_is_not_real(self) -> None:
        self.assertFalse(pii.phone_is_real("+49 12"))


class FindPiiTests(unittest.TestCase):
    """Findings name file and line without echoing personal data."""

    def test_synthetic_email_passes(self) -> None:
        self.assertEqual(
            [], pii.find_pii("user = {'email': 'test@example.com'}\n", "a.py")
        )

    def test_real_email_is_reported(self) -> None:
        text = (
            "contact real.person@company.com\n"  # pii-scan: allow (synthetic fixture)
        )
        findings = pii.find_pii(text, "a.md")
        self.assertEqual(1, len(findings))
        self.assertIn("a.md:1", findings[0])
        self.assertNotIn("real.person", findings[0])

    def test_real_phone_is_reported(self) -> None:
        text = "call +49 171 2345678 now\n"  # pii-scan: allow (synthetic fixture)
        findings = pii.find_pii(text, "a.md")
        self.assertEqual(1, len(findings))
        self.assertIn("phone number", findings[0])

    def test_ai_attribution_line_passes(self) -> None:
        text = "Co-Authored-By: Mistral Vibe <vibe@mistral.ai>\n"
        self.assertEqual([], pii.find_pii(text, "a.md"))

    def test_pragma_line_passes(self) -> None:
        text = "contact real.person@company.com  # pii-scan: allow (synthetic)\n"  # pii-scan: allow (synthetic fixture)
        self.assertEqual([], pii.find_pii(text, "a.md"))


class ThirdPartyContactMetadataTests(unittest.TestCase):
    """Only declared third-party contact addresses are exempt in Composer locks."""

    def test_composer_author_email_is_exempt(self) -> None:
        email = "real.person@company.com"  # pii-scan: allow (synthetic fixture)
        lock = json.dumps(
            {"packages": [{"authors": [{"name": "Example Author", "email": email}]}]}
        )
        self.assertEqual([], pii.find_pii(lock, "composer.lock"))

    def test_composer_support_email_is_exempt(self) -> None:
        email = "real.person@company.com"  # pii-scan: allow (synthetic fixture)
        lock = json.dumps(
            {
                "packages": [
                    {"support": {"email": email, "issues": "https://example.invalid"}}
                ]
            }
        )
        self.assertEqual([], pii.find_pii(lock, "composer.lock"))

    def test_same_email_outside_contact_metadata_is_reported(self) -> None:
        email = "real.person@company.com"  # pii-scan: allow (synthetic fixture)
        lock = json.dumps(
            {"packages": [{"authors": [{"email": email}]}], "contact": email}
        )
        findings = pii.find_pii(lock, "composer.lock")
        self.assertEqual(1, len(findings))

    def test_npm_deprecated_email_is_exempt(self) -> None:
        email = "real.person@company.com"  # pii-scan: allow (synthetic fixture)
        lock = json.dumps(
            {"packages": {"node_modules/example": {"deprecated": f"Old package: {email}"}}}
        )
        self.assertEqual([], pii.find_pii(lock, "package-lock.json"))

    def test_npm_email_outside_deprecated_metadata_is_reported(self) -> None:
        email = "real.person@company.com"  # pii-scan: allow (synthetic fixture)
        lock = json.dumps(
            {"packages": {"node_modules/example": {"deprecated": "Old package"}}, "contact": email}
        )
        self.assertEqual(1, len(pii.find_pii(lock, "package-lock.json")))

    def test_malformed_lock_does_not_exempt_author_email(self) -> None:
        email = "real.person@company.com"  # pii-scan: allow (synthetic fixture)
        findings = pii.find_pii("{not json " + email, "composer.lock")
        self.assertEqual(1, len(findings))


class MainTests(unittest.TestCase):
    """The CLI scans git-tracked text files."""

    def test_git_failure_returns_2(self) -> None:
        with patch("subprocess.run") as run:
            run.return_value.returncode = 1
            run.return_value.stderr = "boom"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(2, pii.main())


class RepositoryTests(unittest.TestCase):
    """The real repository stores no personal data."""

    def test_repository_has_no_pii(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            code = pii.main()
        self.assertEqual(code, 0, output.getvalue())


if __name__ == "__main__":
    unittest.main()
