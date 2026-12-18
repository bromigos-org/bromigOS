"""git's defaults on every bromigOS computer (docs/git-defaults.md): the file bromigos-core ships, and the
.install's include in /etc/gitconfig, on a stand-in root, with the real git.

    python -m unittest discover -s tests/git-defaults -v

Nothing here reads or writes the computer's own /etc/gitconfig or ~/.gitconfig: git is pointed at the stand-in's
with GIT_CONFIG_SYSTEM and GIT_CONFIG_GLOBAL."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "packaging" / "bromigos-core"
INCLUDE = "\tpath = /usr/share/bromigos/git/gitconfig"
WHO = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@example.org"}


class Defaults(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "root"
        shipped = self.root / "usr/share/bromigos/git/gitconfig"
        shipped.parent.mkdir(parents=True)
        shutil.copy(PKG / "gitconfig", shipped)
        (self.root / "etc").mkdir()
        self.etc = self.root / "etc/gitconfig"
        self.home = self.tmp / "home"
        self.home.mkdir()

    def scriptlet(self, what):
        """Run the .install's function in the stand-in root, as pacman runs it: from the root, with bash."""
        subprocess.run(["bash", "-c", f'source "$1"; {what}', "-", str(PKG / "bromigos-core.install")], cwd=self.root, check=True)

    def git(self, *args, cwd=None, check=True):
        # The stand-in root's /etc/gitconfig names the real path of the shipped file: point it at the copy.
        text = self.etc.read_text() if self.etc.exists() else ""
        system = self.tmp / "system.gitconfig"
        system.write_text(text.replace("/usr/share/bromigos/git/gitconfig", str(self.root / "usr/share/bromigos/git/gitconfig")))
        env = {**os.environ, **WHO, "GIT_CONFIG_SYSTEM": str(system), "GIT_CONFIG_GLOBAL": str(self.home / ".gitconfig"),
               "HOME": str(self.home)}
        env.pop("GIT_DIR", None)
        env.pop("GIT_CONFIG_NOSYSTEM", None)
        return subprocess.run(["git", *args], cwd=cwd or self.tmp, env=env, capture_output=True, text=True, check=check)

    def bare(self):
        seed = self.tmp / "seed"
        self.git("init", "-q", "-b", "main", str(seed))
        (seed / "a").write_text("a\n")
        self.git("add", "a", cwd=seed)
        self.git("commit", "-qm", "a", cwd=seed)
        self.git("clone", "-q", "--bare", str(seed), str(self.tmp / "b.git"))
        return self.tmp / "b.git"

    def test_the_shipped_file_says_explicit(self):
        out = subprocess.run(["git", "config", "--file", str(PKG / "gitconfig"), "--list"], capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.split(), ["safe.barerepository=explicit"])
        self.assertIn('"$pkgdir/usr/share/bromigos/git/gitconfig"', (PKG / "PKGBUILD").read_text())

    def test_no_file_yet_gets_one_with_the_include(self):
        self.scriptlet("post_install")
        lines = self.etc.read_text().splitlines()
        self.assertEqual(lines[1:], ["[include]", INCLUDE])
        self.assertEqual(oct(self.etc.stat().st_mode & 0o777), "0o644")
        self.assertEqual(self.git("config", "--system", "--includes", "safe.bareRepository").stdout.strip(), "explicit")

    def test_the_administrators_lines_are_kept_after_it_and_win(self):
        self.etc.write_text("[safe]\n\tbareRepository = all\n[core]\n\tautocrlf = input\n")
        self.etc.chmod(0o640)
        self.scriptlet("post_install")
        self.scriptlet("post_upgrade")
        text = self.etc.read_text()
        self.assertEqual(text.count(INCLUDE), 1, "added once, whatever the updates")
        self.assertTrue(text.endswith("[safe]\n\tbareRepository = all\n[core]\n\tautocrlf = input\n"))
        self.assertEqual(oct(self.etc.stat().st_mode & 0o777), "0o640", "written in place: the mode stays the administrator's")
        self.assertEqual(self.git("config", "--system", "--includes", "safe.bareRepository").stdout.strip(), "all", "the administrator's comes later")
        self.git("-C", str(self.bare()), "log", "-1")

    def test_a_bare_repository_is_used_only_when_named(self):
        self.scriptlet("post_install")
        b = self.bare()
        refused = self.git("-C", str(b), "log", "-1", check=False)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("cannot use bare repository", refused.stderr)
        self.git("--git-dir", str(b), "log", "-1")
        self.git("-c", "safe.bareRepository=all", "-C", str(b), "log", "-1")
        clone = self.tmp / "clone"
        self.git("clone", "-q", str(b), str(clone))
        (clone / "b").write_text("b\n")
        self.git("add", "b", cwd=clone)
        self.git("commit", "-qm", "b", cwd=clone)
        self.git("push", "-q", "origin", "main", cwd=clone)
        self.git("--git-dir", str(b), "worktree", "add", "-q", str(self.tmp / "wt"), "main")
        self.git("status", cwd=self.tmp / "wt")

    def test_a_bare_repository_brought_by_a_clone_is_not_picked_up(self):
        self.scriptlet("post_install")
        outer = self.tmp / "outer"
        self.git("init", "-q", "-b", "main", str(outer))
        self.git("clone", "-q", "--bare", str(self.bare()), str(outer / "kept"))
        for d in ("refs/heads", "objects"):
            (outer / "kept" / d).mkdir(parents=True, exist_ok=True)
            (outer / "kept" / d / ".keep").write_text("")
        self.git("add", "-f", ".", cwd=outer)
        self.git("commit", "-qm", "outer", cwd=outer)
        got = self.tmp / "got"
        self.git("clone", "-q", str(outer), str(got))
        answer = self.git("-C", str(got / "kept"), "rev-parse", "--absolute-git-dir", check=False)
        self.assertNotEqual(answer.returncode, 0)
        self.assertIn("cannot use bare repository", answer.stderr)
        self.git("status", cwd=got)

    def test_a_persons_own_setting_wins(self):
        self.scriptlet("post_install")
        (self.home / ".gitconfig").write_text("[safe]\n\tbareRepository = all\n")
        self.git("-C", str(self.bare()), "log", "-1")

    def test_removal_takes_out_only_its_lines(self):
        self.etc.write_text("[core]\n\tautocrlf = input\n")
        self.scriptlet("post_install")
        self.scriptlet("post_remove")
        self.assertEqual(self.etc.read_text(), "[core]\n\tautocrlf = input\n")
        self.scriptlet("post_install")
        self.etc.write_text(self.etc.read_text().replace("[core]", "[include]\n\tpath = /etc/mine.gitconfig\n[core]"))
        self.scriptlet("post_remove")
        self.assertEqual(self.etc.read_text(), "[include]\n\tpath = /etc/mine.gitconfig\n[core]\n\tautocrlf = input\n")

    def test_removal_of_a_file_it_made_alone_leaves_none(self):
        self.scriptlet("post_install")
        self.scriptlet("post_remove")
        self.assertFalse(self.etc.exists())

    def test_without_the_shipped_file_nothing_is_added(self):
        shutil.rmtree(self.root / "usr")
        self.scriptlet("post_install")
        self.assertFalse(self.etc.exists())


if __name__ == "__main__":
    unittest.main()
