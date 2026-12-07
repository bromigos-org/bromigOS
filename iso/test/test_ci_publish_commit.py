"""iso/publish.sh upload: the commit ISO.json records is the source the medium was built from.

A release's medium is built from its tag, but the workflow's GITHUB_SHA is main's head when the
build started: 0.1.8's ISO.json said 5021fc5f, the tag was on 1b3b1f42. Nothing here touches a
bucket: without the bucket's settings upload stops at them, after it has chosen the commit and
said which ("==> NAME: built from SHA").
"""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
PUBLISH = os.path.join(HERE, "../publish.sh")
INSTALL = os.path.join(HERE, "../../install.sh")


class Commit(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        repo = self.repo = os.path.join(self.d, "repo")
        os.makedirs(os.path.join(repo, "iso"))
        shutil.copy(PUBLISH, os.path.join(repo, "iso/publish.sh"))
        shutil.copy(INSTALL, os.path.join(repo, "install.sh"))
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "release")
        self.tagged = self.git("rev-parse", "HEAD")
        self.git("tag", "v9.9.9")
        self.git("commit", "-q", "--allow-empty", "-m", "after the release")
        self.later = self.git("rev-parse", "HEAD")
        out = os.path.join(self.d, "out")
        os.makedirs(out)
        self.iso = os.path.join(out, "bromigos-9.9.9-x86_64.iso")
        for f in (self.iso, self.iso + ".sig"):
            with open(f, "w") as fh:
                fh.write("medium\n")

    def git(self, *args):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.org",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.org")
        return subprocess.run(["git", "-C", self.repo, *args], env=env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def upload(self, *args, sha=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PKGS_", "GITHUB_SHA"))}
        if sha:
            env["GITHUB_SHA"] = sha
        r = subprocess.run(["bash", os.path.join(self.repo, "iso/publish.sh"), "upload", self.iso,
                            "--channel", "stable", *args], env=env, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)            # no bucket here: it always stops
        return r.stdout + r.stderr

    def test_the_tags_commit_not_the_workflows(self):
        out = self.upload("--tag", "v9.9.9", sha=self.later)
        self.assertIn(f"built from {self.tagged}", out)
        self.assertIn("PKGS_PUBLIC_ENDPOINT isn't set", out)   # chosen, then the bucket

    def test_the_commit_given(self):
        out = self.upload("--tag", "v9.9.9", "--commit", self.tagged, sha=self.later)
        self.assertIn(f"built from {self.tagged}", out)
        self.assertIn("PKGS_PUBLIC_ENDPOINT isn't set", out)

    def test_a_commit_that_isnt_the_tags_is_refused(self):
        out = self.upload("--tag", "v9.9.9", "--commit", self.later)
        self.assertIn(f"isn't v9.9.9's commit ({self.tagged[:12]})", out)
        self.assertNotIn("built from", out)

    def test_without_a_tag_the_workflows_commit(self):
        out = self.upload(sha=self.later)
        self.assertIn(f"built from {self.later}", out)

    def test_a_short_commit_is_refused(self):
        out = self.upload("--commit", self.later[:7])
        self.assertIn("--commit is a full commit hash", out)


if __name__ == "__main__":
    unittest.main()
