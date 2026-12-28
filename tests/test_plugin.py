#!/usr/bin/env python3
"""Plugin manifest, version sync, and marketplace packaging tests."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PluginPackagingTests(unittest.TestCase):
    def test_validate_plugin_passes(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "validate_plugin.py")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Plugin OK:", proc.stdout)

    def test_versions_stay_in_sync(self):
        grok = json.loads((ROOT / ".cursor-plugin" / "plugin.json").read_text(encoding="utf-8"))
        agent = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
        market = json.loads((ROOT / ".cursor-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        self.assertEqual(grok["version"], agent["version"])
        self.assertEqual(grok["version"], market["metadata"]["version"])
        self.assertEqual(grok["version"], market["plugins"][0]["version"])
        self.assertEqual(grok["name"], "ethical-genealogy-agent-kit")

    def test_logo_is_square_svg(self):
        logo = (ROOT / "assets" / "logo.svg").read_text(encoding="utf-8")
        self.assertIn('width="512"', logo)
        self.assertIn('height="512"', logo)
        self.assertIn('fill="#f7f2e8"', logo)


if __name__ == "__main__":
    unittest.main()
