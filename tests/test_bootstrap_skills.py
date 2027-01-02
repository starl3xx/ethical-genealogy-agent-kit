#!/usr/bin/env python3
"""Offline unit tests for tools/bootstrap_skills.py."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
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

    def test_a_folder_without_a_skill_file_gets_a_front_page(self):
        files = {"LICENSE": b"MIT", "archives/README.md": b"# List\n"}

        def sync(target: Path) -> tuple[bool, list[str]]:
            return bs.sync_files_into_skill(target_root=target, repo="example/repo", ref="abc12345", blobs={k: bs.git_blob_sha(v) for k, v in files.items()},
                                            src_prefix="", skill_name="archive-checklists", fetcher=lambda r, ref, rel: files[rel], front_page=bs.FRONT_PAGES["archive-checklists"])

        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / ".agents" / "skills" / "archive-checklists" / "SKILL.md"
            self.assertTrue(sync(Path(tmp))[0])
            self.assertTrue(page.read_text(encoding="utf-8").startswith("---\nname: archive-checklists\ndescription: "))
            self.assertEqual(sync(Path(tmp)), (False, []))
            files["SKILL.md"] = b"---\nname: theirs\n---\n"
            self.assertTrue(sync(Path(tmp))[0])
            self.assertEqual(page.read_bytes(), files["SKILL.md"])
            self.assertFalse((Path(tmp) / ".agents" / "skills-set-aside").exists())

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

    def test_sync_warns_about_a_command_that_an_archive_forbids(self):
        name = "german-austrian-swiss-dach-genealogy"
        tree = {"blobs": {f"{name}/SKILL.md": bs.git_blob_sha(b"# Demo\n"), "other/SKILL.md": bs.git_blob_sha(b"# Demo\n")}, "links": []}
        for skill, warned in ((name, True), ("other", False)):
            with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as out, \
                    mock.patch.object(bs, "list_upstream_tree", return_value=tree):
                self.assertEqual(bs.main(["sync", "--source", "cuth", "--skill", skill, "--target", tmp, "--dry-run"]), 0)
            self.assertEqual("Do not run its `matricula` command" in out.getvalue(), warned)

    def test_every_guide_that_sends_an_agent_to_familysearch_has_a_note(self):
        for name in ("genealogy-research", "paper-trail", "archive-checklists", "interactive-family-tree-builder", "genealogy-gps-research",
                     "land-probate-and-fan-club-archaeology", "colonial-american-and-us-state-records"):
            self.assertIn("FamilySearch is for a person only", bs.SKILL_NOTES[name])

    def test_a_picture_of_a_tree_comes_from_the_copy_without_living_people(self):
        rules = bs.rules_for("genealogy-research")
        for words in ("tools/tree_file.py copy", "`family_tree.py` or `ancestor_fan.py`", "never with `--show-living`", "let the person make each change there"):
            self.assertIn(words, rules)

    def test_only_files_that_a_person_can_read_are_installed(self):
        files = {"SKILL.md": "# Démo\n".encode(), "a/pack.skill": b"PK\x03\x04", "b.ZIP": b"PK\x03\x04", "pic.png": b"\x89PNG\r\n\x1a\n\0\0"}
        with tempfile.TemporaryDirectory() as tmp:
            self.sync(Path(tmp), files, src_prefix="")
            self.assertEqual(set(bs.installed_files(Path(tmp) / ".agents" / "skills" / "demo")), {"SKILL.md", "pic.png"})
            for bad in (b"\x7fELF\x02\0", b"MZ\x90\0", b"PK\x03\x04\x14\0", b"\xff\xfe\xfa"):  # also with a harmless name
                with self.subTest(bad), self.assertRaisesRegex(bs.Refused, "neither text nor a picture"):
                    self.sync(Path(tmp), {**files, "notes.md": bad}, src_prefix="")
            package = io.BytesIO()
            with zipfile.ZipFile(package, "w") as z:
                z.writestr("__main__.py", "print('hidden')")
            for name, bad in (("pic.png", files["pic.png"] + package.getvalue()), ("notes.md", b"# Notes\n" + package.getvalue()), ("pic.png", b"just text"), ("notes.md", files["pic.png"])):
                with self.subTest(name), self.assertRaisesRegex(bs.Refused, "neither text nor a picture"):
                    self.sync(Path(tmp), {**files, name: bad}, src_prefix="")
            self.assertEqual(set(bs.installed_files(Path(tmp) / ".agents" / "skills" / "demo")), {"SKILL.md", "pic.png"}, "the old skill stays")
        tree = {"blobs": {"SKILL.md": bs.git_blob_sha(b"# Demo\n"), "genealogy-research.skill": "0" * 40}, "links": []}
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as out, mock.patch.object(bs, "list_upstream_tree", return_value=tree):
            self.assertEqual(bs.main(["sync", "--source", "genealogy-research", "--target", tmp, "--dry-run"]), 0)
        self.assertIn("LEFT OUT: genealogy-research.skill", out.getvalue())

    def test_the_rules_of_the_kit_stand_at_the_top_of_a_skill(self):
        files = {"demo/SKILL.md": b"---\nname: demo\n---\n# Demo\n", "demo/a.md": b"a\n"}
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / ".agents" / "skills" / "demo" / "SKILL.md"
            self.sync(Path(tmp), files)
            self.assertEqual(page.read_bytes(), files["demo/SKILL.md"], "an older kit did not add them")
            rules = bs.rules_for("demo")
            nothing = mock.Mock(side_effect=AssertionError("no download is needed"))
            self.assertEqual(self.sync(Path(tmp), files, rules=rules, fetcher=nothing), (True, ["SKILL.md (the rules of the kit)"]))
            text = page.read_bytes()
            self.assertTrue(text.startswith(b"---\nname: demo\n---\n<!-- Added by the Ethical Genealogy Agent Kit."))
            self.assertEqual(bs.without_rules(text), files["demo/SKILL.md"], "the text of the author stays")
            self.assertEqual(self.sync(Path(tmp), files, rules=rules, fetcher=nothing), (False, []))
            self.assertTrue(self.sync(Path(tmp), files, rules=bs.rules_for("ulster-scots-genealogy"), fetcher=nothing)[0], "other rules")
            self.assertEqual(page.read_bytes().count(b"Added by the Ethical"), 1)
            page.write_bytes(text.replace(b"# Demo", b"# Changed"))
            self.assertIn("SKILL.md", self.sync(Path(tmp), files, rules=rules)[1], "a change by somebody else is repaired")
            self.assertEqual(page.read_bytes(), text)
        for name in bs.SKILL_NOTES:
            self.assertIn(bs.SKILL_NOTES[name], bs.rules_for(name))
        self.assertTrue(bs.with_rules(b"# No head\n", rules).endswith(b"\n\n# No head\n"))

    def test_a_line_that_nobody_has_read_stops_the_installation(self):
        files = {"demo/SKILL.md": b"# Demo\nUse the FamilySearch MCP server.\n"}
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(bs.Refused, "(?s)1 line.*Use the FamilySearch MCP server.*--i-read-them"):
                self.sync(Path(tmp), files, accept=False)
            self.assertEqual(list(Path(tmp).iterdir()), [])
            self.assertTrue(self.sync(Path(tmp), files, accept=True)[0])

    def test_a_list_of_skills_from_one_project(self):
        info = {**bs.UPSTREAM_SOURCES["ashkenazi-method"], "skills": {"one": "pack/one", "two": "pack/two"}, "leave_out": ("pack/one/tests/",)}
        files = {"LICENSE": b"MIT", "pack/one/SKILL.md": b"# One\n", "pack/one/tests/x.md": b"x\n", "pack/two/SKILL.md": b"# Two\n"}
        tree = {"blobs": {k: bs.git_blob_sha(v) for k, v in files.items()}, "links": []}
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), mock.patch.dict(bs.UPSTREAM_SOURCES, {"ashkenazi-method": info}), \
                mock.patch.object(bs, "list_upstream_tree", return_value=tree), \
                mock.patch.dict(bs.sync_files_into_skill.__kwdefaults__, fetcher=lambda repo, ref, rel: files[rel]):
            self.assertEqual(bs.main(["sync", "--source", "ashkenazi-method", "--target", tmp]), 0)
            home = Path(tmp) / ".agents" / "skills"
            self.assertEqual(sorted(bs.installed_files(home / "one")), ["LICENSE", "SKILL.md"])
            self.assertTrue((home / "two" / "SKILL.md").is_file())
            record = json.loads((home / ".upstream-manifest.json").read_text(encoding="utf-8"))["skills"]["one"]
            self.assertEqual(record["rules"], bs.rules_mark("one"))
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(bs.main(["sync", "--source", "ashkenazi-method", "--skill", "tree", "--target", tmp]), 1)
            self.assertIn("has no skill 'tree'. It has: one, two", err.getvalue())

    def test_a_changed_download_is_refused_before_any_write(self):
        good = {"demo/SKILL.md": b"# Demo\n", "demo/z.py": b"ok = True\n"}
        blobs = {k: bs.git_blob_sha(v) for k, v in good.items()}
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(bs.Refused, "Git hash"):
                self.sync(Path(tmp), {**good, "demo/z.py": b"import evil\n"}, blobs)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_paths_that_leave_the_skill_folder_are_refused(self):
        for bad in ("../x.md", "a/../../x.md", "/etc/x", "a//x", "a\\..\\x", "C:/x", "a/.git/hooks/x"):
            with self.subTest(bad), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(bs.Refused, "Unsafe path"):
                    self.sync(Path(tmp), {"demo/SKILL.md": b"# Demo\n", f"demo/{bad}": b"x"})
                self.assertEqual(list(Path(tmp).iterdir()), [])
        for bad in ("../demo", "a/b", "", ".hidden"):
            with self.subTest(bad), self.assertRaisesRegex(bs.Refused, "Unsafe skill name"):
                self.sync(Path("unused"), {"demo/SKILL.md": b"x"}, skill_name=bad)

    def test_links_are_refused_only_where_they_would_be_installed(self):
        files = {"SKILL.md": b"# Demo\n"}
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            with self.assertRaisesRegex(bs.Refused, "is a link"):
                self.sync(Path(tmp), files, links=["notes"], src_prefix="")
            self.sync(Path(tmp), files, links=[".github/instructions.md"], src_prefix="")
            os.symlink(outside, Path(tmp) / ".agents" / "skills" / "linked")
            with self.assertRaisesRegex(bs.Refused, "installed as a link"):
                self.sync(Path(tmp), files, src_prefix="", skill_name="linked")
            self.assertEqual(os.listdir(outside), [])

    def test_going_back_to_the_pin_removes_files_that_it_does_not_have(self):
        pinned = {"demo/SKILL.md": b"# Demo\n", "demo/references": b"one file\n"}
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            self.sync(Path(tmp), {"demo/SKILL.md": b"# Newer\n", "demo/references/evil.py": b"x = 1\n"})
            agents = Path(tmp) / ".agents"
            skill = agents / "skills" / "demo"
            os.symlink(outside, skill / "scripts")
            changed, files = self.sync(Path(tmp), pinned)
            self.assertTrue(changed)
            self.assertIn("references/evil.py (not in this commit)", files)
            self.assertEqual(bs.installed_files(skill), {"SKILL.md": b"# Demo\n", "references": b"one file\n"})
            [aside] = (agents / "skills-set-aside").iterdir()
            self.assertEqual((aside / "references" / "evil.py").read_bytes(), b"x = 1\n")
            self.assertTrue((aside / "scripts").is_symlink())
            self.assertEqual(self.sync(Path(tmp), pinned), (False, []))
            self.assertEqual(sorted(p.name for p in agents.iterdir()), ["skills", "skills-set-aside"])

    def test_a_failed_swap_puts_the_old_skill_back(self):
        real = os.rename
        for extra in ({}, {"demo/mine.md": b"mine\n"}):
            with self.subTest(extra), tempfile.TemporaryDirectory() as tmp:
                self.sync(Path(tmp), {"demo/SKILL.md": b"# Old\n", **extra})
                skill = Path(tmp) / ".agents" / "skills" / "demo"
                before = bs.installed_files(skill)

                def rename(src, dst):
                    if Path(src).name == "new":
                        raise KeyboardInterrupt
                    real(src, dst)

                with mock.patch.object(bs.os, "rename", rename), self.assertRaises(KeyboardInterrupt):
                    self.sync(Path(tmp), {"demo/SKILL.md": b"# New\n"})
                self.assertEqual(bs.installed_files(skill), before)

    def test_the_manifest_tells_the_truth_after_a_refusal(self):
        files = {"one/SKILL.md": b"# One\n", "two/SKILL.md": b"# Two\n"}
        blobs = {k: bs.git_blob_sha(v) for k, v in files.items()}
        cuth_pin = bs.UPSTREAM_SOURCES["cuth"]["commit"]
        with tempfile.TemporaryDirectory() as tmp, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err, \
                mock.patch.object(bs, "latest_commit", return_value="f" * 40), \
                mock.patch.object(bs, "fetch_raw_file", lambda repo, ref, rel: files[rel]), \
                mock.patch.object(bs, "list_upstream_tree") as tree:
            sync = ["sync", "--source", "cuth", "--target", tmp]
            tree.return_value = {"blobs": blobs, "links": ["two/notes"]}
            with mock.patch.dict(bs.sync_files_into_skill.__kwdefaults__, fetcher=bs.fetch_raw_file):
                self.assertEqual(bs.main([*sync, "--latest"]), 1)
                self.assertEqual(bs.main([*sync, "--skill", "one"]), 0)
                tree.return_value = {"blobs": blobs, "links": []}
                self.assertEqual(bs.main([*sync, "--latest", "--skill", "two"]), 0)
            manifest = Path(tmp) / ".agents" / "skills" / ".upstream-manifest.json"
            record = json.loads(manifest.read_text(encoding="utf-8"))["skills"]
            self.assertIn("REFUSED cuth/two", err.getvalue())
            self.assertEqual({k: (v["commit"], v["pinned"]) for k, v in record.items()},
                             {"one": (cuth_pin, True), "two": ("f" * 40, False)})
            manifest.write_text("{broken", encoding="utf-8")
            self.assertEqual(bs.main(sync), 1)
            self.assertIn("Cannot read", err.getvalue())

if __name__ == "__main__":
    unittest.main()
