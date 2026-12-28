"""The disk audit: it only looks, it protects what is nowhere else, and the demo never looks at this computer."""
from __future__ import annotations

import ast
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import desk_demo  # noqa: E402
import disk_hygiene as disk  # noqa: E402
import setup  # noqa: E402

LATER = time.time() + 40 * 3600  # so that the test's own files are not "in use"


@unittest.skipUnless(os.name == "posix", "the commands are for a POSIX shell")
class DiskTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="disk-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.first = self.home / "family"
        self.git("init", "-q", "-b", "main", str(self.first), cwd=self.home)
        (self.first / ".gitignore").write_text("dist/\n.cache/\n.env\nfamily-notes/\n__pycache__/\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "start")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.first)

    def git(self, *args: str, cwd: Path | None = None) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd or self.first, check=True, capture_output=True)

    def tree(self, name: str) -> Path:
        self.git("worktree", "add", "-q", str(self.home / name), "-b", "b-" + "".join(c for c in name if c.isalnum()))
        return self.home / name

    def files(self) -> dict[str, tuple[int, float]]:
        return {str(p): (p.lstat().st_size, p.lstat().st_mtime) for p in self.home.rglob("*")}

    def rows(self, **more: object) -> dict[str, dict]:
        return {r["name"]: r for r in disk.audit(self.first, now=LATER, **more)["worktrees"]}  # type: ignore[arg-type]

    def run_command(self, command: str) -> str:
        return subprocess.run(command, shell=True, check=True, capture_output=True, text=True, cwd=self.first).stdout

    def test_it_can_only_look(self):
        source = (ROOT / "tools" / "disk_hygiene.py").read_text(encoding="utf-8")
        called = {n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "") for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Call)}
        self.assertFalse(called & {"unlink", "remove", "rmtree", "rmdir", "removedirs", "rename", "write_text", "write_bytes", "open", "mkdir", "system", "Popen", "kill", "truncate", "chmod", "utime"})
        self.assertEqual(source.count("subprocess.run("), 1, "every program goes through git(), which knows only questions")
        for args in (("worktree", "remove", "x"), ("clean", "-fd"), ("branch", "-D", "x"), ("worktree", "prune"), ("worktree",)):
            with self.assertRaises(ValueError):
                disk.git(*args, cwd=self.first)
        side = self.tree("side")
        (side / "dist").mkdir()
        (side / "dist" / "page.html").write_text("x" * 9000, encoding="utf-8")
        before = self.files()
        disk.as_text(disk.audit(self.first, scratches=[self.home / "side" / "dist"], now=LATER))
        self.assertEqual(self.files(), before)

    def test_what_each_worktree_is(self):
        self.tree("done")
        dirty, ahead, private, locked, gone = (self.tree(n) for n in ("dirty", "ahead", "private", "locked", "gone"))
        (dirty / "new.txt").write_text("x", encoding="utf-8")
        self.git("commit", "-q", "--allow-empty", "-m", "more", cwd=ahead)
        (private / "family-notes").mkdir()
        (private / "family-notes" / "talk.txt").write_text("x", encoding="utf-8")
        self.git("worktree", "lock", str(locked))
        shutil.rmtree(gone)
        rows = self.rows()
        self.assertEqual({n: r["kind"] for n, r in rows.items()}, {"family": "primary", "done": "merged", "dirty": "dirty", "ahead": "unmerged", "private": "merged", "locked": "merged", "gone": "missing"})
        self.assertEqual([n for n, r in rows.items() if r["commands"]], ["done"])
        self.assertIn("family-notes", " ".join(rows["private"]["keep"]), "git would delete it without a word")
        self.assertTrue(all(r["keep"] for n, r in rows.items() if n != "done"))
        fresh = {r["name"]: r for r in disk.audit(self.first)["worktrees"]}["done"]
        self.assertEqual(fresh["commands"], [], "a new worktree looks merged, and an agent may have started in it")
        self.assertIn("last 24 hours", fresh["keep"][0])
        self.run_command(rows["done"]["commands"][0]["look"])
        self.run_command(rows["done"]["commands"][0]["run"])
        self.assertFalse((self.home / "done").exists())

    def test_what_git_status_does_not_say(self):
        self.git("config", "status.showUntrackedFiles", "no")
        new, edited, building = self.tree("new"), self.tree("edited"), self.tree("building")
        (new / "u.txt").write_text("notes", encoding="utf-8")
        self.git("update-index", "--skip-worktree", ".gitignore", cwd=edited)
        (edited / ".gitignore").write_text("dist/\nmine/\n", encoding="utf-8")
        (building / ".cache").mkdir()
        (building / ".cache" / "film.bin").write_bytes(b"x" * 9000)
        rows = self.rows()
        self.assertEqual(rows["new"]["kind"], "dirty")
        self.assertIn("skip-worktree", " ".join(rows["edited"]["keep"]))
        self.assertIn("can hold downloads", rows["building"]["caches"][0]["why"], "no build makes a download again")
        self.assertEqual([r["commands"] for r in rows.values()], [[]] * 4)
        clean = self.tree("clean")
        command = self.rows()["clean"]["commands"][0]
        (clean / "late.txt").write_text("came after the list", encoding="utf-8")
        self.assertIn("late.txt", self.run_command(command["look"]))
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_command(command["run"])
        self.assertTrue((clean / "late.txt").exists())

    def test_a_cache_is_a_copy_only_if_every_byte_is_the_same(self):
        side, mine = self.tree("side"), self.first / ".cache"
        for folder in (mine, side / ".cache"):
            folder.mkdir()
            (folder / "state.db").write_bytes(b"a" * 9000)

        def why() -> str:
            return self.rows()["side"]["caches"][0]["why"]

        self.assertEqual(why(), "")
        (side / ".cache" / "state.db").write_bytes(b"b" * 9000)
        self.assertIn("state.db", why(), "the same size is not the same file")
        self.assertEqual(self.rows()["side"]["commands"], [])
        shutil.rmtree(mine)
        os.symlink(side / ".cache", mine)
        self.assertIn("no folder like this", why(), "a link to this very folder is no second copy")
        mine.unlink()
        shutil.copytree(side / ".cache", mine)
        self.assertEqual(why(), "")
        os.symlink("/", side / ".cache" / "out")
        self.assertIn("links", why())

    def test_a_project_inside_a_project(self):
        pages, tool = self.tree("pages"), self.tree("tool")
        self.git("init", "-q", str(pages / "dist"))
        self.git("init", "-q", str(tool / ".venv" / "src" / "mine"))
        with open(self.first / ".git" / "info" / "exclude", "a", encoding="utf-8") as fh:
            fh.write(".venv/\n")
        rows = self.rows()
        self.assertEqual(rows["pages"]["caches"][0]["why"], "It has a Git project in it.")
        self.assertIn(".venv", " ".join(rows["tool"]["keep"]))
        self.assertEqual([r["commands"] for r in rows.values()], [[]] * 3)

    def test_an_app_removes_its_own_worktree(self):
        (self.home / ".t3" / "worktrees").mkdir(parents=True)
        self.git("worktree", "add", "-q", str(self.home / ".t3" / "worktrees" / "job"), "-b", "job")
        cache = self.home / ".t3" / "worktrees" / "job" / ".cache"
        for folder in (cache, self.first / ".cache"):
            folder.mkdir()
            (folder / "a.bin").write_bytes(b"x" * 20000)
        row = self.rows()["job"]
        self.assertIn("An app made it", " ".join(row["keep"]))
        self.assertEqual(len(row["commands"]), 1, "only the build files may go")
        self.assertIn("clean -fdX -- .cache", row["commands"][0]["run"])

    def test_build_folders(self):
        side = self.tree("it's a side")
        for folder in (self.first / "dist", self.first / ".cache", side / "dist", side / ".cache"):
            folder.mkdir()
            (folder / "big.bin").write_bytes(b"x" * 50000)
        (side / ".env").write_text("KEY=1", encoding="utf-8")
        (side / "notes.txt").write_text("not committed", encoding="utf-8")
        rows = self.rows()
        self.assertFalse(rows["family"]["caches"][0]["free"], "the original stays")
        self.assertEqual([c["free"] for c in rows["it's a side"]["caches"]], [True, True])
        command = rows["it's a side"]["commands"][0]
        self.assertIn("The main copy has the same files", command["does"])
        self.assertIn("Would remove", self.run_command(command["look"]))
        self.git("worktree", "lock", str(side))
        self.assertEqual(self.rows()["it's a side"]["commands"], [])
        self.git("worktree", "unlock", str(side))
        self.assertTrue((side / "dist").exists())
        self.run_command(command["run"])
        self.assertFalse((side / "dist").exists() or (side / ".cache").exists())
        self.assertTrue((side / ".env").exists() and (side / "notes.txt").exists() and (self.first / "dist").exists())
        (side / "dist").mkdir()
        (side / "dist" / "kept.html").write_text("x", encoding="utf-8")
        self.git("add", "-f", "dist/kept.html", cwd=side)
        self.assertEqual(self.rows()["it's a side"]["caches"][0]["why"], "Git has files in it.")
        os.symlink(self.first / "dist", side / ".cache")
        self.assertEqual([c["name"] for c in self.rows()["it's a side"]["caches"]], ["dist"], "a link takes no space")

    def test_downloads(self):
        box = self.home / "my downloads"
        for name in ("iowa/a.JPG", "iowa/deep/b.pdf", "iowa/film.tar.gz", "iowa/a.txt", "iowa/list.json", "iowa/ocr.jsonl.gz", "now/c.png", "code/.git/HEAD", "code/d.tif", "job/node_modules/app/logo.png", "e.zip", "e.md"):
            (box / name).parent.mkdir(parents=True, exist_ok=True)
            (box / name).write_bytes(b"x" * 9000)
        old = time.time() - 60 * 3600
        for path in box.rglob("*"):
            os.utime(path, (old, old))
        fresh = disk.audit(self.first, scratches=[box])["scratch"][0]["rows"]
        self.assertEqual([r["commands"] for r in fresh], [[]] * 5, "files from an archive have old dates, and came just now")
        os.utime(box / "now" / "c.png", (LATER, LATER))
        found = disk.audit(self.first, scratches=[box], now=LATER)["scratch"][0]
        rows = {r["name"]: r for r in found["rows"]}
        self.assertEqual(found["problem"], "")
        self.assertEqual(rows["iowa"]["raw"], rows["iowa"]["text"], "three downloads, three transcripts")
        self.assertEqual({n for n, r in rows.items() if r["commands"]}, {"iowa", "(files that are in no folder)"})
        self.assertIn("Git project", " ".join(rows["code"]["keep"]))
        self.assertIn("node_modules", " ".join(rows["job"]["keep"]))
        self.assertIn("changed in the last", " ".join(rows["now"]["keep"]))
        for name in ("iowa", "(files that are in no folder)"):
            look, run = (rows[name]["commands"][0][k] for k in ("look", "run"))
            self.assertEqual(self.run_command(look), "", "the command looks at the dates again")
            look, run = (c.replace(" -mtime +0 -ctime +0", "") for c in (look, run))
            self.assertNotIn(".txt", self.run_command(look))
            self.run_command(run)
        self.assertEqual(sorted(p.relative_to(box).as_posix() for p in box.rglob("*") if p.is_file()),
                         ["code/.git/HEAD", "code/d.tif", "e.md", "iowa/a.txt", "iowa/list.json", "iowa/ocr.jsonl.gz", "job/node_modules/app/logo.png", "now/c.png"])

    def test_folders_that_are_not_downloads(self):
        with mock.patch.object(Path, "home", return_value=self.home / "me"):
            (self.home / "me" / ".cache" / "uv" / "archive-v0").mkdir(parents=True)
            photos = self.home / "me" / "Pictures" / "trip"
            photos.mkdir(parents=True)
            (photos / "a.jpg").write_bytes(b"x" * 9000)
            row = next(r for r in disk.audit(self.first, scratches=[photos.parent], now=LATER)["scratch"][0]["rows"] if r["raw"])
            self.assertEqual((row["commands"], "personal folder" in row["keep"][0]), ([], True))
            other = self.home / "other-archive"
            self.git("init", "-q", str(other))
            (other / "media" / "scans").mkdir(parents=True)
            for folder in (other, other / "media", Path(str(self.first).upper()), Path("/"), self.home / "me", self.home, self.first, self.first / "sub", self.home / "me" / ".cache" / "uv" / "archive-v0", self.home / "nowhere"):
                with self.subTest(folder=folder.name):
                    (self.first / "sub").mkdir(exist_ok=True)
                    got = disk.audit(self.first, scratches=[folder])["scratch"][0]
                    self.assertTrue(got["problem"])
                    self.assertEqual(got["rows"], [])

    def test_the_command_line(self):
        env = {**os.environ, "GENEALOGY_COORD_DIR": str(self.home / "coord")}
        done = subprocess.run([sys.executable, str(ROOT / "tools" / "coord.py"), "disk", "--json", "--warn-gib", "99999999"], cwd=self.first, env=env, capture_output=True, text=True, check=True)
        self.assertTrue(json.loads(done.stdout)["disk"]["low"])
        text = disk.as_text(disk.audit(self.first, warn_gib=0.0))
        self.assertIn("This tool deleted nothing", text)
        self.assertNotIn("LOW", text)
        with self.assertRaises(SystemExit), mock.patch.object(sys, "stderr"):
            disk.main(["--cache", "../x"])

    def test_the_demo_never_looks_at_this_computer(self):
        coord = self.home / "coord"
        coord.mkdir()
        with mock.patch.dict(os.environ, {"DESK_DEMO": "1", "GENEALOGY_COORD_DIR": str(coord)}), \
                mock.patch.object(disk, "audit", side_effect=AssertionError("looked")), mock.patch.object(disk, "free_space", side_effect=AssertionError("looked")):
            self.assertIs(setup.storage(), desk_demo.STORAGE)
            self.assertFalse(setup.page_view()["low"])
        invented = json.dumps(desk_demo.STORAGE)
        self.assertNotIn("/Users/", invented)
        self.assertNotIn("/home/", invented)
        real = disk.audit(self.first)
        self.assertEqual(set(desk_demo.STORAGE), set(real), "the page gets the same fields")
        self.assertEqual({k for r in desk_demo.STORAGE["worktrees"] for k in r}, {k for r in real["worktrees"] for k in r})
        for command in (c for r in desk_demo.STORAGE["worktrees"] for c in r["commands"]):
            self.assertTrue(shlex.split(command["run"])[0] == "git")


if __name__ == "__main__":
    unittest.main()
