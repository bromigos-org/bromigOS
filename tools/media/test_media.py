"""Tests for tools/media/media.py: globs, the sources digest, check, status and run, on a throwaway repository."""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import media  # noqa: E402

MANIFEST = textwrap.dedent('''
    format = 1
    repo = "test"
    licence = "MIT"
    public = true

    [coverage]
    paths = ["docs/images/**"]

    [jobs.draw]
    run = "for i in ${MEDIA_IDS//,/ }; do cp src/$i.txt {out}/$i.png; done"

    [[assets]]
    id = "one"
    out = ["docs/images/one.png"]
    shows = "one"
    how = "render"
    job = "draw"
    pick = "one.png"
    sources = ["src/one.txt", "lib/**/*.py"]

    [[assets]]
    id = "drawn"
    out = ["docs/images/drawn.png"]
    shows = "drawn by hand"
    how = "hand"
    sources = ["src/"]
''')


def sh(cwd, *args):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


class Globs(unittest.TestCase):
    def test_globs(self):
        r = media.glob_re
        self.assertTrue(r("lib/**/*.py").match("lib/a.py"))
        self.assertTrue(r("lib/**/*.py").match("lib/x/y/a.py"))
        self.assertFalse(r("lib/*.py").match("lib/x/a.py"))
        self.assertTrue(r("src/").match("src/deep/file"))
        self.assertFalse(r("src/").match("srcx/file"))
        self.assertTrue(r("a?c").match("abc"))


class Repo(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.root = Path(self.t.name)
        (self.root / "src").mkdir()
        (self.root / "lib" / "x").mkdir(parents=True)
        (self.root / "docs" / "images").mkdir(parents=True)
        (self.root / "src" / "one.txt").write_text("v1")
        (self.root / "lib" / "x" / "a.py").write_text("a = 1")
        (self.root / "docs" / "images" / "one.png").write_text("old")
        (self.root / "docs" / "images" / "drawn.png").write_text("drawn")
        (self.root / "media.toml").write_text(MANIFEST)
        sh(self.root, "git", "init", "-q")
        sh(self.root, "git", "-c", "user.email=t@example.com", "-c", "user.name=t", "add", "-A")
        sh(self.root, "git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-qm", "init")
        self.cwd = os.getcwd()
        os.chdir(self.root)

    def tearDown(self):
        os.chdir(self.cwd)
        self.t.cleanup()

    def status(self):
        m = media.Manifest(self.root)
        tree = media.Tree(self.root)
        return {a["id"]: media.status_of(m, tree, a) for a in m.assets}

    def test_check_coverage(self):
        (self.root / "docs" / "images" / "stray.png").write_text("x")
        m = media.Manifest(self.root)
        errs = media.problems(m, media.Tree(self.root))
        self.assertIn(("(coverage)", "docs/images/stray.png is shown but no asset makes it"), errs)

    def test_lock_then_stale_then_run(self):
        self.assertEqual(self.status()["one"]["state"], "unlocked")
        self.assertEqual(media.main(["lock", "--from-history"]), 0)
        self.assertEqual(self.status()["one"]["state"], "fresh")
        (self.root / "lib" / "x" / "a.py").write_text("a = 2")
        st = self.status()
        self.assertEqual(st["one"]["state"], "stale")
        self.assertEqual(st["drawn"]["state"], "fresh")
        self.assertEqual(media.main(["run", "--stale"]), 0)
        self.assertEqual((self.root / "docs" / "images" / "one.png").read_text(), "v1")
        self.assertEqual(self.status()["one"]["state"], "fresh")
        lock = json.loads((self.root / "media.lock.json").read_text())
        self.assertEqual(lock["one"]["by"], "media run")

    def test_hand_edit_is_unverified(self):
        media.main(["lock"])
        (self.root / "docs" / "images" / "drawn.png").write_text("changed")
        self.assertEqual(self.status()["drawn"]["state"], "unverified")

    def test_digest_matches_tree_at_commit(self):
        m = media.Manifest(self.root)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.root, capture_output=True, text=True).stdout.strip()
        a = m.by_id["one"]
        self.assertEqual(media.sources_digest(media.Tree(self.root), a["sources"]),
                         media.sources_digest(media.Tree(self.root, head), a["sources"]))


if __name__ == "__main__":
    unittest.main()
