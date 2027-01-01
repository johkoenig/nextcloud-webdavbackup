# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors
"""Tests for .github/workflows/tools/check_doc_language.py (EG-DOC-11). Synthetic data only."""

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import check_doc_language as language

ENGLISH_TEXT = (
    "This is the authoritative documentation for the project. It describes how the tools work and how each "
    "document is used. Every developer can read this text and understand the process that is defined here. "
    "The documentation is written in English because English is the standard for all developer documents."
)

GERMAN_TEXT = (
    "Dies ist die authoritative Dokumentation des Projekts. Der Hund und die Katze sind im Haus, und das ist "
    "ein Test für die Dokumentation. Eine Datei mit deutschen Sätzen und Markerwörtern, die nicht Englisch "
    "sind. Wir prüfen die Sprache des Dokuments, die Markerwörter und den Text der Datei genau."
)


class MarkerCountTests(unittest.TestCase):
    """Stopword markers distinguish English and German text."""

    def test_english_text_counts_english_markers(self) -> None:
        english, german = language.marker_counts(ENGLISH_TEXT)
        self.assertGreater(english, 0)
        self.assertEqual(0, german)

    def test_german_text_counts_german_markers(self) -> None:
        english, german = language.marker_counts(GERMAN_TEXT)
        self.assertGreater(german, english)


class ClearlyNonEnglishTests(unittest.TestCase):
    """Only clear German dominance with enough text is flagged."""

    def test_german_document_is_flagged(self) -> None:
        self.assertTrue(language.is_clearly_non_english(GERMAN_TEXT))

    def test_english_document_is_not_flagged(self) -> None:
        self.assertFalse(language.is_clearly_non_english(ENGLISH_TEXT))

    def test_short_german_text_is_not_flagged(self) -> None:
        self.assertFalse(
            language.is_clearly_non_english("Der Hund und die Katze sind im Haus.")
        )


class NameClassificationTests(unittest.TestCase):
    """Translations and scope are derived from the file name."""

    def test_language_suffix_marks_translation(self) -> None:
        self.assertTrue(language.is_translation("README.de.md"))
        self.assertFalse(language.is_translation("README.md"))
        self.assertFalse(language.is_translation("docs/adr/0001-rule-catalog-v2.md"))

    def test_authoritative_scope(self) -> None:
        self.assertTrue(language.in_authoritative_scope("README.md"))
        self.assertTrue(
            language.in_authoritative_scope("docs/adr/0001-rule-catalog-v2.md")
        )
        self.assertFalse(language.in_authoritative_scope("rules/EG-DOC-11.md"))


class MainTests(unittest.TestCase):
    """The CLI scans git-tracked Markdown documents."""

    def test_git_failure_returns_2(self) -> None:
        with patch("subprocess.run") as run:
            run.return_value.returncode = 1
            run.return_value.stderr = "boom"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(2, language.main())


class RepositoryTests(unittest.TestCase):
    """The real repository documentation is authoritative English."""

    def test_repository_documentation_is_english(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            code = language.main()
        self.assertEqual(code, 0, output.getvalue())


if __name__ == "__main__":
    unittest.main()
