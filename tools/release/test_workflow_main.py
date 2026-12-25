"""No workflow writes to main (docs/lab-models.md, "The weekly refresh").

main also lives on our own git server, which copies it to GitHub. A commit made only at
GitHub stops that copy. So a workflow that has a change leaves it on a branch, and this holds
every workflow's own steps to it. The weekly lab catalog run was the one that did write: its
step runs here against a repository in the temp folder.

Run: python3 -m unittest discover -s tools/release -v
"""
import glob
import os
import re
import subprocess
import tempfile
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CATALOG = "homelab/share/lab/models.toml"
BRANCH = "lab-catalog/refresh"
WRITES = re.compile(r"""\bgit\b[^\n;&|]*\bpush\b[^\n;&|]*[\s:"'/+]main(?![\w/-])"""
                    r"|\bgh\s+pr\s+merge\b|/pulls/\S+/merge\b|repos/\S+/merges\b|git/refs/heads/main\b")


def steps():
    for path in sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.y*ml"))):
        with open(path, encoding="utf-8") as handle:
            for job in (yaml.safe_load(handle).get("jobs") or {}).values():
                for step in job.get("steps") or []:
                    yield os.path.basename(path), step


class NoWorkflowWritesMain(unittest.TestCase):
    def test_the_pattern_finds_what_writes(self):
        for line in ('git push -q origin "HEAD:main"', "git push origin main", "git push origin HEAD:refs/heads/main",
                     'gh pr merge "$url" --squash', "gh api -X PUT repos/o/r/pulls/7/merge", "gh api repos/o/r/merges -f base=main"):
            self.assertRegex(line, WRITES)
        for line in ('git push -q -f origin "HEAD:refs/heads/$branch"', "git fetch -q origin main", 'git push origin "$tag"',
                     "git push origin HEAD:refs/heads/main-watch"):
            self.assertNotRegex(line, WRITES)

    def test_no_step_does(self):
        found = [f"{name}: {line.strip()}" for name, step in steps() for line in str(step.get("run") or "").splitlines()
                 if WRITES.search(line) and not line.lstrip().startswith("#")]
        self.assertEqual(found, [])


class TheCatalogsBranch(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = folder.name
        self.work, self.origin = os.path.join(self.home, "work"), os.path.join(self.home, "origin.git")
        self.git("init", "-q", "--bare", "-b", "main", self.origin, cwd=self.home)
        self.git("clone", "-q", self.origin, self.work, cwd=self.home)
        self.propose("one\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "start")
        self.git("push", "-q", "origin", "HEAD:refs/heads/main")
        self.git("fetch", "-q", "origin")
        self.main = self.git("rev-parse", "HEAD")
        found = [step["run"] for name, step in steps() if name == "lab-catalog.yml" and "branch" in step.get("name", "")]
        self.assertEqual(len(found), 1)
        self.report = os.path.join(self.home, "report.md")
        self.assertIn("/tmp/report.md", found[0])
        self.script = found[0].replace("/tmp/report.md", self.report)

    def env(self, **more):
        return {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **more}

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=cwd or self.work,
                              env=self.env(), check=True, capture_output=True, text=True).stdout.strip()

    def propose(self, text):
        path = os.path.join(self.work, CATALOG)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def run_step(self, changed):
        """The step in a checkout of main with the proposal in it; afterwards a fresh checkout for the next run."""
        out = subprocess.run(["bash", "-e", "-c", self.script], cwd=self.work, env=self.env(CHANGED=changed), capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.git("checkout", "-q", "--force", "--detach", "origin/main")
        if self.git("branch", "--list", BRANCH):
            self.git("branch", "-q", "-D", BRANCH)
        self.assertEqual(self.at("main"), self.main, "main was written")
        return out.stdout

    def at(self, branch):
        return self.git("ls-remote", self.origin, f"refs/heads/{branch}").split("\t")[0]

    def test_a_change_waits_on_the_branch_as_one_commit_on_main(self):
        self.propose("two\n")
        self.run_step("true")
        there = self.at(BRANCH)
        self.assertEqual(self.git("rev-parse", f"{there}^"), self.main)
        self.assertEqual(self.git("diff", "--name-only", self.main, there), CATALOG)
        with open(self.report, encoding="utf-8") as handle:
            self.assertIn(f"`{BRANCH}`, commit {there}", handle.read())

    def test_the_same_change_keeps_its_commit_and_a_newer_one_replaces_it(self):
        self.propose("two\n")
        self.run_step("true")
        first = self.at(BRANCH)
        self.propose("two\n")
        self.assertIn("already", self.run_step("true"))
        self.assertEqual(self.at(BRANCH), first)
        self.propose("three\n")
        self.run_step("true")
        self.assertNotEqual(self.at(BRANCH), first)
        self.assertEqual(self.git("rev-parse", f"{self.at(BRANCH)}^"), self.main)

    def test_the_same_result_from_another_file_on_main_is_a_new_commit(self):
        for name, text, kept in (("README.md", "x\n", True), (CATALOG, "a part of two\n", False)):
            with self.subTest(changed_on_main=name):
                self.propose("two\n")
                self.run_step("true")
                first = self.at(BRANCH)
                with open(os.path.join(self.work, name), "w", encoding="utf-8") as handle:
                    handle.write(text)
                self.git("add", name)
                self.git("commit", "-q", "-m", "somebody's change")
                self.main = self.git("rev-parse", "HEAD")
                self.git("push", "-q", "origin", "HEAD:refs/heads/main")
                self.git("fetch", "-q", "origin")
                self.propose("two\n")
                self.run_step("true")
                self.assertEqual(self.at(BRANCH) == first, kept)
                if not kept:
                    self.assertEqual(self.git("rev-parse", f"{self.at(BRANCH)}^"), self.main)

    def test_a_branch_that_was_brought_in_is_deleted(self):
        self.assertEqual(self.run_step("false"), "")
        self.propose("two\n")
        self.run_step("true")
        self.run_step("false")
        self.assertEqual(self.at(BRANCH), "")


if __name__ == "__main__":
    unittest.main()
