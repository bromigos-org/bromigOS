"""managedrepos.py: the repositories a command needs, fetched into bromigos's own copy and kept
newest, against real git repositories in a temporary folder (an "origin" and a user's own
checkout). Nothing reaches GitHub."""
import os
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock

from bromigos_homelab import managedrepos as R

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def sh(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env={**os.environ, **GIT_ENV}).stdout.strip()


@unittest.skipUnless(shutil.which("git"), "needs git")
class Managed(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.old_env = {k: os.environ.get(k) for k in GIT_ENV}
        os.environ.update(GIT_ENV)
        self.home = os.path.join(self.tmp, "home")
        self.root = os.path.join(self.tmp, "cache", "bromigos", "repos")
        # the "GitHub" repository, and a user's own checkout of it on a detached HEAD
        self.work = os.path.join(self.tmp, "work")
        os.makedirs(self.work)
        sh("init", "-q", "-b", "main", cwd=self.work)
        self.commit("first")
        self.origin = os.path.join(self.tmp, "platform.git")
        sh("clone", "-q", "--bare", self.work, self.origin)
        self.mine = os.path.join(self.home, "github.com", "bromigos-org", "platform")
        sh("clone", "-q", self.origin, self.mine)
        sh("checkout", "-q", "--detach", cwd=self.mine)
        self.said = []

    def tearDown(self):
        for k, v in self.old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def commit(self, words):
        with open(os.path.join(self.work, "file.txt"), "a") as handle:
            handle.write(words + "\n")
        sh("add", "file.txt", cwd=self.work)
        sh("commit", "-q", "-m", words, cwd=self.work)

    def push(self, words):
        self.commit(words)
        sh("push", "-q", self.origin, "main", cwd=self.work)

    def get(self, **kw):
        return R.get("platform", say=self.said.append, root=self.root, home=self.home, protocol=lambda: "", **kw)

    def head(self, path):
        return sh("rev-parse", "HEAD", cwd=path)

    def test_first_run_clones_from_where_the_users_own_checkout_points(self):
        path = self.get()
        self.assertEqual(path, os.path.join(self.root, "platform"))
        self.assertEqual(sh("remote", "get-url", "origin", cwd=path), self.origin)
        self.assertEqual(self.head(path), sh("--git-dir", self.origin, "rev-parse", "main"))
        self.assertIn("getting the repository from GitHub", self.said[0])

    def test_each_run_brings_it_to_origins_newest_and_leaves_the_users_checkout_alone(self):
        path = self.get()
        mine_before = self.head(self.mine)
        self.push("second")
        self.push("third")
        self.said.clear()
        self.get()
        self.assertEqual(self.head(path), sh("--git-dir", self.origin, "rev-parse", "main"))
        self.assertEqual(len(self.said), 1)
        self.assertIn("brought up to date with origin/main (2 new commits", self.said[0])
        self.assertEqual(self.head(self.mine), mine_before, "the user's own checkout is never pulled")
        self.assertEqual(sh("rev-parse", "--abbrev-ref", "HEAD", cwd=self.mine), "HEAD", "still detached")

    def test_nothing_new_says_nothing(self):
        self.get()
        self.said.clear()
        self.get()
        self.assertEqual(self.said, [])

    def test_a_clone_made_by_hand_at_that_path_is_adopted(self):
        os.makedirs(self.root)
        by_hand = os.path.join(self.root, "platform")
        sh("clone", "-q", self.origin, by_hand)
        marker = os.path.join(by_hand, ".git", "adopted")
        open(marker, "w").close()
        self.push("second")
        self.assertEqual(self.get(), by_hand)
        self.assertTrue(os.path.exists(marker), "the same clone, never cloned again")
        self.assertEqual(self.head(by_hand), sh("--git-dir", self.origin, "rev-parse", "main"))
        self.assertFalse(any("getting the repository" in s for s in self.said))

    def test_offline_uses_the_copy_and_says_how_old_it_is(self):
        path = self.get()
        for marker in (R.FETCHED, "FETCH_HEAD", "HEAD"):
            if os.path.exists(os.path.join(path, ".git", marker)):
                os.utime(os.path.join(path, ".git", marker), (1000, 1000))
        sh("remote", "set-url", "origin", os.path.join(self.tmp, "gone.git"), cwd=path)
        self.said.clear()
        clock = 1000 + 3 * 3600 + 5
        self.assertEqual(R.get("platform", say=self.said.append, root=self.root, home=self.home,
                               protocol=lambda: "", now=lambda: clock), path)
        self.assertEqual(self.said, ["platform: couldn't reach GitHub; using the copy from 3 hours ago"])

    def test_a_copy_moves_with_the_overlays_server_and_its_default_branch(self):
        path = self.get()
        server = os.path.join(self.tmp, "server")
        os.makedirs(server)
        with unittest.mock.patch.object(R, "_overlay", lambda key: f"file://{server}" if key == "repos.default" else ""):
            self.get()   # nothing there yet: the copy stays as it was
        self.assertEqual(sh("remote", "get-url", "origin", cwd=path), self.origin)
        self.push("only on the new server")
        sh("clone", "-q", "--bare", self.work, os.path.join(server, "platform.git"))
        sh("branch", "-m", "main", "trunk", cwd=os.path.join(server, "platform.git"))
        with unittest.mock.patch.object(R, "_overlay", lambda key: f"file://{server}" if key == "repos.default" else ""):
            with self.assertRaises(R.RepoError):   # its default branch can't be learned: the next run asks again
                self.get(run=lambda args, **kw: (1, "") if "set-head" in args else R.git(args, **kw))
            self.assertEqual(self.get(), path)
        self.assertEqual(sh("remote", "get-url", "origin", cwd=path), f"file://{server}/platform.git")
        self.assertEqual(sh("rev-parse", "HEAD", cwd=path), sh("rev-parse", "HEAD", cwd=self.work))
        self.assertEqual(sh("branch", "--show-current", cwd=path), "trunk")

    def test_an_explicit_path_is_used_as_it_is(self):
        self.assertEqual(self.get(override=self.mine), self.mine)
        self.assertFalse(os.path.exists(self.root), "no copy made")
        with self.assertRaises(R.RepoError):
            self.get(override=os.path.join(self.tmp, "nothing"))

    def test_a_folder_that_isnt_a_clone_is_never_overwritten(self):
        os.makedirs(os.path.join(self.root, "platform"))
        open(os.path.join(self.root, "platform", "notes.txt"), "w").close()
        with self.assertRaises(R.RepoError):
            self.get()


class Source(unittest.TestCase):
    def overlay(self, **values):
        return unittest.mock.patch.object(R, "_overlay", lambda key: values.get(key.removeprefix("repos."), ""))

    def test_the_overlay_names_one_server_for_all_and_a_repository_may_have_its_own(self):
        with self.overlay(default="https://git.example.net/lab/", platform="ssh://git@example.org/p.git"):
            self.assertEqual(R.source("homelab", home="/nonexistent"), "https://git.example.net/lab/homelab.git")
            self.assertEqual(R.source("platform", home="/nonexistent"), "ssh://git@example.org/p.git")
        with self.overlay(default="https://git.example.net/lab", platform="someone/theirs"):
            self.assertEqual(R.source("platform", home="/nonexistent", protocol=lambda: "https"), "https://github.com/someone/theirs.git")

    def test_without_a_checkout_github_by_the_users_protocol(self):
        home = self.enterContext(tempfile.TemporaryDirectory())
        self.assertEqual(R.source("homelab", home=home, protocol=lambda: "ssh"), "git@github.com:bromigos-org/homelab.git")
        self.assertEqual(R.source("homelab", home=home, protocol=lambda: "https"), "https://github.com/bromigos-org/homelab.git")
        os.makedirs(os.path.join(home, ".ssh"))
        open(os.path.join(home, ".ssh", "id_ed25519.pub"), "w").close()
        self.assertEqual(R.source("homelab", home=home, protocol=lambda: ""), "git@github.com:bromigos-org/homelab.git")

    def test_the_cache_folder(self):
        old = os.environ.get("XDG_CACHE_HOME")
        os.environ["XDG_CACHE_HOME"] = "/x/cache"
        try:
            self.assertEqual(R.cache_root(), "/x/cache/bromigos/repos")
        finally:
            if old is None:
                os.environ.pop("XDG_CACHE_HOME")
            else:
                os.environ["XDG_CACHE_HOME"] = old


if __name__ == "__main__":
    unittest.main()
