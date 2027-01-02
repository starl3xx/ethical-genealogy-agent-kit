"""The text of a GitHub Release comes from CHANGELOG.md, and everybody who follows the releases gets it by email."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / ".github" / "scripts"), str(ROOT / "tools")]

import bump_plugin_version as bump  # noqa: E402
import release_notes as notes  # noqa: E402

REPO = "example/kit"
CHANGELOG = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
SMALL = """# Changelog

## 1.0.12 — 2026-01-03

**Please update if you use the desk.** See [the guide](docs/GUIDE.md#start) and [a site](https://example.org/a).

- By [@writer](https://example.org/w) and @writer, for `@decorator` and `[x](y.md)`; not a@example.org or checkout@v4.

## 1.0.1 — 2026-01-02

- The first one.
"""


class ReleaseNotesTests(unittest.TestCase):
    def test_an_entry_ends_at_the_next_version(self):
        self.assertEqual(notes.entry(SMALL, "1.0.1"), "- The first one.")
        self.assertNotIn("The first one", notes.entry(SMALL, "1.0.12"))
        self.assertNotIn("1.0.12", notes.entry(SMALL, "1.0.12"))

    def test_a_version_without_an_entry_stops_the_release(self):
        for text in (SMALL, SMALL + "\n## 1.0.2 — 2026-01-04\n"):
            with self.assertRaisesRegex(SystemExit, "no entry for 1.0.2"):
                notes.entry(text, "1.0.2")

    def test_the_title_says_when_it_is_urgent(self):
        self.assertEqual(notes.title("1.0.12", notes.entry(SMALL, "1.0.12")), "1.0.12: please update")
        self.assertEqual(notes.title("1.0.1", notes.entry(SMALL, "1.0.1")), "1.0.1")

    def test_links_work_outside_the_repository(self):
        text = notes.body(notes.entry(SMALL, "1.0.12"), "1.0.12", REPO)
        self.assertIn("[the guide](https://github.com/example/kit/blob/v1.0.12/docs/GUIDE.md#start)", text)
        self.assertIn("[a site](https://example.org/a)", text)
        self.assertIn("`[x](y.md)`", text)

    def test_nobody_is_notified_by_name(self):
        text = notes.body(notes.entry(SMALL, "1.0.12"), "1.0.12", REPO)
        self.assertIn("[`@writer`](https://example.org/w) and `@writer`, for `@decorator`", text)
        self.assertIn("not a@example.org or checkout@v4", text)

    def test_one_line_about_the_app_comes_last(self):
        text = notes.body(notes.entry(SMALL, "1.0.1"), "1.0.1", REPO)
        self.assertEqual(text.rstrip().splitlines()[-1], notes.CLOSING)
        self.assertEqual(text.count("Kinmark"), 1)
        self.assertEqual(notes.LINK.findall(notes.CLOSING), [])
        self.assertIn("](https://kinmark.family/?s=kit-release)", notes.CLOSING)

    def test_every_version_in_the_changelog_makes_a_release(self):
        versions = re.findall(r"(?m)^## (\d+\.\d+\.\d+)\b", CHANGELOG)
        self.assertIn(bump.current_version(), versions)
        for version in versions:
            with self.subTest(version=version):
                text = notes.body(notes.entry(CHANGELOG, version), version, REPO)
                self.assertNotRegex(notes.CODE.sub("", text), r"\]\((?!https://)")
                for path in re.findall(rf"{REPO}/blob/v{re.escape(version)}/([^)#]+)", text):
                    self.assertTrue((ROOT / path).exists(), path)

    def test_the_workflow_makes_the_release_last(self):
        flow = (ROOT / ".github" / "workflows" / "plugin.yml").read_text(encoding="utf-8")
        steps = re.findall(r"- name: (.+)", flow)
        self.assertEqual(steps[-1], "Publish the release")
        self.assertIn(".github/scripts/release_notes.py", flow)


if __name__ == "__main__":
    unittest.main()
