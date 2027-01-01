# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 The engineering-guidelines contributors
"""Tests for the Markdown table compactor (EG-DOC-31)."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401  # puts .github/workflows/tools on sys.path for tool imports
import compact_tables


class CompactTests(unittest.TestCase):
    """Separator rows and data rows become compact; other lines pass through."""

    def test_padded_separator_is_tightened(self) -> None:
        """A stock mdformat-gfm separator becomes the space-free form."""
        self.assertEqual("|---|---|", compact_tables.compact("| --- | --- |"))

    def test_alignment_colons_survive(self) -> None:
        """Alignment colons remain in place while spaces disappear."""
        self.assertEqual("|:---|---:|", compact_tables.compact("| :--- | ---: |"))

    def test_dash_padded_separator_is_collapsed(self) -> None:
        """mdformat-gfm dash-padding collapses to three dashes per column."""
        self.assertEqual(
            "|---|---|",
            compact_tables.compact(
                "|-------------------|------------------------------------------|"
            ),
        )

    def test_padded_data_row_is_compacted(self) -> None:
        """Aligned data rows shrink to exactly the necessary width."""
        self.assertEqual(
            "| ID | Title |",
            compact_tables.compact("| ID     | Title               |"),
        )

    def test_compact_data_row_is_unchanged(self) -> None:
        """Already compact rows are idempotent."""
        self.assertEqual("| a | b |", compact_tables.compact("| a | b |"))

    def test_non_table_lines_are_unchanged(self) -> None:
        """Prose, content rows without padding, and empty lines pass through."""
        for line in ("prose | with | pipes", "", "|---|---|", "no table at all"):
            with self.subTest(line=line):
                self.assertEqual(line, compact_tables.compact(line))


class FenceTests(unittest.TestCase):
    """Tables inside fenced code blocks are literals and stay unchanged."""

    def test_aligned_table_inside_fence_is_unchanged(self) -> None:
        """The aligned bad-table example keeps its authored form."""
        lines = [
            "```markdown\n",
            "| Name        | Value             |\n",
            "|-------------|-------------------|\n",
            "| foo         | bar               |\n",
            "```\n",
        ]
        self.assertEqual(lines, compact_tables.compact_lines(lines))

    def test_table_outside_fence_is_compacted(self) -> None:
        """Compaction still applies to tables outside fenced code blocks."""
        lines = [
            "| a    | b |\n",
            "| --- | --- |\n",
            "```text\n",
            "| x    | y |\n",
            "```\n",
            "| c    | d |\n",
        ]
        self.assertEqual(
            [
                "| a | b |\n",
                "|---|---|\n",
                "```text\n",
                "| x    | y |\n",
                "```\n",
                "| c | d |\n",
            ],
            compact_tables.compact_lines(lines),
        )

    def test_unclosed_fence_skips_to_end_of_file(self) -> None:
        """An unclosed fence swallows the rest of the file, as in CommonMark."""
        lines = ["```python\n", "| a    | b |\n"]
        self.assertEqual(lines, compact_tables.compact_lines(lines))


class MainTests(unittest.TestCase):
    """main() compacts the given files in place."""

    def test_main_compacts_file_in_place(self) -> None:
        """Padded separators and aligned rows are rewritten, the rest stays."""
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "table.md")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("| a    | b |\n| --- | --- |\n| 1 | 2 |\n")
            argv = sys.argv
            sys.argv = ["compact_tables.py", path]
            try:
                self.assertEqual(0, compact_tables.main())
            finally:
                sys.argv = argv
            with open(path, encoding="utf-8") as handle:
                self.assertEqual("| a | b |\n|---|---|\n| 1 | 2 |\n", handle.read())

    def test_check_accepts_compact_input_without_modifying_it(self) -> None:
        """Read-only mode returns success for canonical tables."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "table.md"
            content = "| a | b |\n|---|---|\n"
            path.write_text(content, encoding="utf-8")
            self.assertEqual(0, compact_tables.main(["--check", str(path)]))
            self.assertEqual(content, path.read_text(encoding="utf-8"))

    def test_check_rejects_padded_input_without_modifying_it(self) -> None:
        """Read-only mode reports findings without rewriting the file."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "table.md"
            content = "| a    | b |\n| --- | --- |\n"
            path.write_text(content, encoding="utf-8")
            self.assertEqual(1, compact_tables.main(["--check", str(path)]))
            self.assertEqual(content, path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
