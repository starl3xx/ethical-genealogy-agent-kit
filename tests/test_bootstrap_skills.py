#!/usr/bin/env python3
"""Offline unit tests for tools/bootstrap_skills.py."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import bootstrap_skills as bs  # noqa: E402


class BootstrapSkillsTests(unittest.TestCase):
    def test_install_local_copies_bundled_skills_and_creates_claude_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            names = bs.install_local_skills(target)
            self.assertIn("library-of-congress-ethical-access", names)
            self.assertIn("multi-agent-genealogy-coordinator", names)
            self.assertIn("archival-document-restore", names)

            for name in names:
                self.assertTrue((target / ".agents" / "skills" / name / "SKILL.md").is_file())
                sym = target / ".claude" / "skills" / name
                self.assertTrue(sym.is_symlink())
                self.assertEqual(os.readlink(sym), f"../../.agents/skills/{name}")

    def test_sync_files_preserves_upstream_license_and_notice(self):
        fake_files = {
            "LICENSE": b"Apache License 2.0",
            "NOTICE": b"Upstream Notice",
            "demo-skill/SKILL.md": b"---\nname: demo-skill\n---\n# Demo\n",
            "demo-skill/scripts/helper.py": b"def ok():\n    return True\n",
        }
        blobs = {k: bs.git_blob_sha(v) for k, v in fake_files.items()}

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            changed, files = bs.sync_files_into_skill(
                target_root=target,
                repo="example/repo",
                ref="abc12345",
                blobs=blobs,
                src_prefix="demo-skill",
                skill_name="demo-skill",
                dry_run=False,
                fetcher=lambda r, ref, rel: fake_files[rel],
            )
            self.assertTrue(changed)
            self.assertIn("LICENSE", files)
            self.assertIn("NOTICE", files)
            sk = target / ".agents" / "skills" / "demo-skill"
            self.assertEqual((sk / "LICENSE").read_bytes(), b"Apache License 2.0")
            self.assertEqual((sk / "NOTICE").read_bytes(), b"Upstream Notice")
            self.assertTrue((target / ".claude" / "skills" / "demo-skill").is_symlink())

            # Second sync with identical SHAs should detect zero changes
            changed2, files2 = bs.sync_files_into_skill(
                target_root=target,
                repo="example/repo",
                ref="abc12345",
                blobs=blobs,
                src_prefix="demo-skill",
                skill_name="demo-skill",
                dry_run=False,
                fetcher=lambda r, ref, rel: fake_files[rel],
            )
            self.assertFalse(changed2)
            self.assertEqual(files2, [])


if __name__ == "__main__":
    unittest.main()
