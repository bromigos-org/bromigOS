"""The pull requests the release workflows open: prepare.sh's and ghost-package.yml's own shell, with real git and a
stand-in for gh (docs/release.md, "When main lives on our own git server").

Run: python3 -m unittest discover -s tools/release -p test_pull_requests.py -v
"""
import os
import re
import subprocess
import tempfile
import time
import unittest

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PKGBUILD = "packaging/bromigos-ghost/PKGBUILD"
BRANCH = "packaging/bromigos-ghost-0.1.31"
GITHUB, OURS = "noreply@github.com", "lane@example.invalid"
GH = """#!/bin/sh
printf '%s\\n' "$*" >> "$GH_LOG"
case "$1 $2" in
  "pr list") ;;
  "pr create") echo https://github.com/x/y/pull/1 ;;
  "pr edit") exit "${LABEL_FAILS:-0}" ;;
esac
"""


class PullRequests(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.root, self.repo = box.name, os.path.join(box.name, "repo")
        os.makedirs(os.path.join(self.root, "bin"))
        for name, text in {"gh": GH, "python3": "#!/bin/sh\n"}.items():      # python3: the privacy check, tested in test_release.py
            path = os.path.join(self.root, "bin", name)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
            os.chmod(path, 0o755)
        self.env = {**os.environ, "PATH": os.path.join(self.root, "bin") + os.pathsep + os.environ["PATH"], "GH_LOG": os.path.join(self.root, "gh.log"),
                    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "RUNNER_TEMP": self.root, "GITHUB_STEP_SUMMARY": os.path.join(self.root, "summary"),
                    "GITHUB_REF": "refs/heads/main", "GH_TOKEN": "x", "READ_TOKEN": "x", "PRIVACY_PATTERNS": "x", "HAVE_RELEASE_TOKEN": "1", "DRY_RUN": "",
                    "REPO": "bromigos-org/bromigOS", "VERSION": "0.1.31", "COMMIT": "a" * 40, "TAG": "v0.1.31", "URL": "https://github.com/x"}

    def git(self, *args, env=None):
        return subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True, text=True, env={**self.env, **(env or {})}).stdout.strip()

    def main_merged_by(self, email):
        """A checkout of main as actions/checkout leaves it, its newest commit by `email`, with the PKGBUILD moved."""
        far = os.path.join(self.root, "far.git")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", far], check=True, env=self.env)
        subprocess.run(["git", "init", "-q", "-b", "main", self.repo], check=True, env=self.env)
        os.makedirs(os.path.join(self.repo, os.path.dirname(PKGBUILD)))
        self.write("pkgver=0.1.30\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "one", env={f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER") for what, value in (("NAME", "x"), ("EMAIL", email))})
        self.git("remote", "add", "origin", far)
        self.git("push", "-q", "origin", "main")
        self.write("pkgver=0.1.31\n")

    def write(self, text):
        with open(os.path.join(self.repo, PKGBUILD), "w", encoding="utf-8") as handle:
            handle.write(text)

    def package(self, **env):
        with open(os.path.join(ROOT, ".github/workflows/ghost-package.yml"), encoding="utf-8") as handle:
            step = next(step for step in yaml.safe_load(handle)["jobs"]["bump"]["steps"] if step.get("name") == "The pull request")
        done = subprocess.run(["bash", "-c", step["run"]], cwd=self.repo, capture_output=True, text=True, env={**self.env, **env})
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def asked(self):
        with open(self.env["GH_LOG"], encoding="utf-8") as handle:
            return [line for line in handle.read().splitlines() if line.startswith(("pr create", "pr edit"))]

    def test_at_github_the_package_opens_one_and_asks_for_its_review(self):
        self.main_merged_by(GITHUB)
        self.package()
        create, label = self.asked()
        self.assertIn(f"--head {BRANCH}", create)
        self.assertEqual(label, "pr edit https://github.com/x/y/pull/1 --add-label builder-review")

    def test_a_label_that_cannot_be_set_is_said_and_stops_nothing(self):
        self.main_merged_by(GITHUB)
        self.assertIn("::warning::https://github.com/x/y/pull/1 has no label", self.package(LABEL_FAILS="1"))

    def test_on_our_own_server_the_branch_is_pushed_once_a_day_and_none_opened(self):
        self.main_merged_by(OURS)
        self.package()
        first = self.git("ls-remote", "origin", f"refs/heads/{BRANCH}")
        self.assertTrue(first)

        def again(text="pkgver=0.1.31\n"):
            self.git("checkout", "-q", "-f", "main")
            self.write(text)
            return self.package()
        self.assertIn("pushed already", again())
        self.assertEqual(self.git("ls-remote", "origin", f"refs/heads/{BRANCH}"), first)
        # another change isn't held back, and the same one goes again after a day
        self.assertIn("Pushed", again("pkgver=0.1.31\npkgrel=2\n"))
        self.git("checkout", "-q", "-f", "-B", BRANCH, "main")
        self.write("pkgver=0.1.31\n")
        old = f"{int(time.time()) - 90000} +0000"
        self.git("commit", "-q", "-am", "old", env={"GIT_COMMITTER_DATE": old, "GIT_AUTHOR_DATE": old})
        self.git("push", "-q", "-f", "origin", BRANCH)
        self.assertIn("Pushed", again())
        self.assertEqual(self.asked(), [])

    def test_a_dry_run_pushes_and_opens_nothing(self):
        for email in (GITHUB, OURS):
            with self.subTest(email=email), tempfile.TemporaryDirectory() as box:
                self.root, self.repo = box, os.path.join(box, "repo")
                self.main_merged_by(email)
                self.assertIn("would: push", self.package(DRY_RUN="1"))
                self.assertEqual(self.git("ls-remote", "origin", f"refs/heads/{BRANCH}"), "")
                self.assertEqual(self.asked(), [])

    def test_a_release_asks_for_its_review_and_vectors_side_and_a_dry_run_do_not(self):
        with open(os.path.join(HERE, "prepare.sh"), encoding="utf-8") as handle:
            function = re.search(r"(?ms)^  pr\(\) \{.*?^  \}$", handle.read()).group(0)
        for repo, dry, labelled in (("bromigos-org/bromigOS", "", True), ("bromigos-org/vector", "", False), ("bromigos-org/bromigOS", "1", False)):
            with self.subTest(repo=repo, dry=dry):
                open(self.env["GH_LOG"], "w").close()
                done = subprocess.run(["bash", "-euo", "pipefail", "-c", f'branch=b tag=v1 dry={dry}\n{function}\necho "$(pr {repo} /dev/null x)"'],
                                      capture_output=True, text=True, env=self.env)
                self.assertEqual((done.returncode, done.stdout), (0, "https://github.com/x/y/pull/1\n"), done.stderr)
                self.assertEqual("pr edit https://github.com/x/y/pull/1 --add-label builder-review" in self.asked(), labelled)


if __name__ == "__main__":
    unittest.main()
