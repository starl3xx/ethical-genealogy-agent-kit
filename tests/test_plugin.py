#!/usr/bin/env python3
"""Plugin manifest, version sync, and marketplace packaging tests."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import bump_plugin_version as bump  # noqa: E402


def versions(manifest: dict) -> list[str]:
    parts = [manifest["metadata"], *manifest["plugins"]] if "plugins" in manifest else [manifest]
    return [part["version"] for part in parts]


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

    def test_a_bump_changes_the_version_everywhere(self):
        self.assertEqual({v for path in bump.MANIFESTS for v in versions(bump.load(path))}, {bump.current_version()})
        with tempfile.TemporaryDirectory() as tmp:
            copies = [Path(tmp) / str(i) / path.name for i, path in enumerate(bump.MANIFESTS)]
            for path, copy in zip(bump.MANIFESTS, copies):
                copy.parent.mkdir()
                copy.write_bytes(path.read_bytes())
            with mock.patch.object(bump, "MANIFESTS", copies):
                bump.write_version("9.8.7")
            self.assertEqual({v for copy in copies for v in versions(bump.load(copy))}, {"9.8.7"})
        workflow = (ROOT / ".github" / "workflows" / "plugin.yml").read_text(encoding="utf-8")
        committed = next(line.split()[2:] for line in workflow.splitlines() if line.strip().startswith("git add "))
        for path in bump.MANIFESTS:
            self.assertTrue(set(committed) & {path.name, path.parent.name}, f"plugin.yml does not commit {path}")

    def test_logo_is_square_svg(self):
        logo = (ROOT / "assets" / "logo.svg").read_text(encoding="utf-8")
        self.assertIn('width="512"', logo)
        self.assertIn('height="512"', logo)
        self.assertIn('fill="#14342d"', logo)
        self.assertEqual(logo, (ROOT / "assets" / "icon.svg").read_text(encoding="utf-8"), "one mark everywhere")


if __name__ == "__main__":
    unittest.main()
