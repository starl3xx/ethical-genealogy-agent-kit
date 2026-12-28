#!/usr/bin/env python3
"""Offline unit tests for tools/bootstrap_skills.py."""
from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

    def sync(self, target, files, blobs=None, **kw):
        blobs = blobs or {k: bs.git_blob_sha(v) for k, v in files.items()}
        args = dict(target_root=target, repo="example/repo", ref="abc12345", blobs=blobs, src_prefix="demo",
                    skill_name="demo", fetcher=lambda repo, ref, rel: files[rel])
        return bs.sync_files_into_skill(**{**args, **kw})

    def test_every_source_is_pinned_to_a_full_commit(self):
        for key, info in bs.UPSTREAM_SOURCES.items():
            self.assertRegex(info["commit"], r"^[0-9a-f]{40}$", key)

    def test_sync_uses_the_pin_unless_latest_is_given(self):
        seen = []
        files = {"skills/paper-trail/SKILL.md": b"# Demo\n"}

        def tree(repo, commit):
            seen.append(commit)
            return {"blobs": {k: bs.git_blob_sha(v) for k, v in files.items()}, "links": []}

        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as out, \
                mock.patch.object(bs, "list_upstream_tree", tree), \
                mock.patch.object(bs, "latest_commit", return_value="f" * 40) as latest:
            base = ["sync", "--source", "paper-trail", "--target", tmp, "--dry-run"]
            self.assertEqual(bs.main(base), 0)
            latest.assert_not_called()
            self.assertEqual(bs.main([*base, "--latest"]), 0)
        self.assertEqual(seen, [bs.UPSTREAM_SOURCES["paper-trail"]["commit"], "f" * 40])
        self.assertIn("/compare/", out.getvalue())

    def test_a_changed_download_is_refused_before_any_write(self):
        good = {"demo/SKILL.md": b"# Demo\n", "demo/z.py": b"ok = True\n"}
        blobs = {k: bs.git_blob_sha(v) for k, v in good.items()}
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "Git hash"):
                self.sync(Path(tmp), {**good, "demo/z.py": b"import evil\n"}, blobs)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_paths_that_leave_the_skill_folder_are_refused(self):
        for bad in ("../x.md", "a/../../x.md", "/etc/x", "a//x", "a\\..\\x", "C:/x", "a/.git/hooks/x"):
            with self.subTest(bad), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(ValueError, "Unsafe path"):
                    self.sync(Path(tmp), {"demo/SKILL.md": b"# Demo\n", f"demo/{bad}": b"x"})
                self.assertEqual(list(Path(tmp).iterdir()), [])
        for bad in ("../demo", "a/b", "", ".hidden"):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, "Unsafe skill name"):
                self.sync(Path("unused"), {"demo/SKILL.md": b"x"}, skill_name=bad)

    def test_links_are_refused(self):
        files = {"demo/SKILL.md": b"# Demo\n", "demo/scripts/run.py": b"ok = True\n"}
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            with self.assertRaisesRegex(ValueError, "is a link"):
                self.sync(Path(tmp), files, links=["demo/notes"])
            skill = Path(tmp) / ".agents" / "skills" / "demo"
            skill.mkdir(parents=True)
            os.symlink(outside, skill / "scripts")
            with self.assertRaisesRegex(ValueError, "a link leads outside"):
                self.sync(Path(tmp), files)
            self.assertEqual(os.listdir(outside), [])


if __name__ == "__main__":
    unittest.main()
