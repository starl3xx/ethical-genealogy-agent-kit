"""GitHub shows a code block as plain text when it directly follows an HTML line."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ReadmeLayoutTests(unittest.TestCase):
    def test_blank_line_between_html_and_code_block(self):
        pages = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
        for page in pages:
            lines = page.read_text(encoding="utf-8").splitlines()
            in_code = False
            for number, line in enumerate(lines, 1):
                if not line.startswith("```"):
                    continue
                if not in_code and number > 1:
                    self.assertNotRegex(
                        lines[number - 2], re.compile(r"^\s*</?[a-zA-Z]"),
                        f"{page.name}:{number}: put a blank line before this code block")
                in_code = not in_code


if __name__ == "__main__":
    unittest.main()
