#!/usr/bin/env python3
"""Automated public-repository hygiene, link, syntax, and anti-leak verification."""
from __future__ import annotations

import py_compile
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ALLOWED_EMAIL_DOMAINS = {"example.com", "example.org", "loc.gov", "ask.loc.gov", "nara.gov", "users.noreply.github.com"}
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


class PublicHygieneTests(unittest.TestCase):
    def iter_repo_files(self):
        for p in sorted(ROOT.rglob("*")):
            if not p.is_file():
                continue
            if any(part in (".git", "__pycache__", ".cache") for part in p.parts):
                continue
            yield p

    def test_all_python_files_compile(self):
        py_files = [p for p in self.iter_repo_files() if p.suffix == ".py"]
        self.assertGreaterEqual(len(py_files), 6)
        for fp in py_files:
            py_compile.compile(str(fp), doraise=True)

    def test_zero_personal_emails_or_local_paths(self):
        allowed_pattern_files = {
            "tools/coord.py",
            "tests/test_coord.py",
            "tests/test_public_hygiene.py",
            "docs/PRIVACY_AND_ZERO_LEAKS.md",
        }
        forbidden_patterns = [
            re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
            re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
            re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        ]
        for fp in self.iter_repo_files():
            rel = str(fp.relative_to(ROOT))
            text = fp.read_text(encoding="utf-8", errors="replace")
            if rel not in allowed_pattern_files:
                for pat in forbidden_patterns:
                    self.assertNotRegex(text, pat, f"Secret pattern leaked in {rel}")
            for m in EMAIL_RE.finditer(text):
                dom = m.group(1).lower()
                self.assertIn(dom, ALLOWED_EMAIL_DOMAINS, f"Unexpected email domain {dom!r} in {rel}: {m.group(0)}")
            if rel not in allowed_pattern_files:
                self.assertNotRegex(text, r"/Users/[A-Za-z0-9._-]+/", f"macOS path leaked in {rel}")
                self.assertNotRegex(text, r"/home/[A-Za-z0-9._-]+/", f"Linux home path leaked in {rel}")
                self.assertNotIn("file:///", text, f"file:/// URI leaked in {rel}")

    def test_all_relative_markdown_links_resolve(self):
        md_files = [p for p in self.iter_repo_files() if p.suffix == ".md"]
        self.assertGreaterEqual(len(md_files), 7)
        for md in md_files:
            text = md.read_text(encoding="utf-8", errors="replace")
            for m in LINK_RE.finditer(text):
                target = m.group(1).strip()
                if target.startswith(("http://", "https://", "#", "mailto:")):
                    continue
                target_path = target.split("#", 1)[0]
                if not target_path:
                    continue
                resolved = (md.parent / target_path).resolve()
                self.assertTrue(
                    resolved.exists(),
                    f"Broken relative link in {md.relative_to(ROOT)}: {target} -> {resolved}",
                )


if __name__ == "__main__":
    unittest.main()
