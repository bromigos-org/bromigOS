"""A release starts once, by whichever of the two starts is right, and not at all when that can't be told
(tools/release/start.py, release-start.yml; docs/release.md, "When main lives on our own git server").

Run: python3 -m unittest discover -s tools/release -v
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import release  # noqa: E402
import start  # noqa: E402

LANE = "merge-queue@example.invalid"


def current(tag="v0.1.2-rc1", version="0.1.2", kind="rc"):
    return json.dumps({"tag": tag, "version": version, "kind": kind})


class Start(unittest.TestCase):
    PULL = {"number": 7, "merged_at": "2026-12-21T10:00:00Z", "base": {"ref": "main"}}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.origin, self.repo = os.path.join(folder.name, "origin.git"), os.path.join(folder.name, "work")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.origin], check=True)
        subprocess.run(["git", "clone", "-q", self.origin, self.repo], check=True, capture_output=True)
        self.git("checkout", "-q", "-B", "main")
        self.before = self.commit({start.CURRENT: current("v0.1.1", "0.1.1", "stable"), "CHANGELOG.md": "old\n", "README.md": "a\n"})
        self.asked = []

    def git(self, *args, committer=LANE):
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": committer}
        return subprocess.run(["git", "-C", self.repo, *args], env=env, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, files, committer=LANE):
        for name, text in files.items():
            path = os.path.join(self.repo, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x", committer=committer)
        return self.git("rev-parse", "HEAD")

    def decide(self, *pulls, before=None):
        def api(path):
            self.asked.append(path)
            return list(pulls)
        return start.decide(self.repo, before or self.before, self.git("rev-parse", "HEAD"), api)[0]

    def refused(self, words, *pulls, **more):
        with self.assertRaises(start.Refused) as caught:
            self.decide(*pulls, **more)
        self.assertIn(words, str(caught.exception))

    def test_one_that_landed_on_our_own_server_is_started_with_its_own_commit(self):
        sha = self.commit({start.CURRENT: current(), "CHANGELOG.md": "new\n"})
        self.commit({"README.md": "b\n"})          # the copy brought more than one landing at once
        self.assertEqual(self.decide(), ("v0.1.2-rc1", sha))
        self.assertIn(sha, self.asked[0])

    def test_a_stable_one_too(self):
        sha = self.commit({start.CURRENT: current("v0.1.2", "0.1.2", "stable")})
        self.assertEqual(self.decide(), ("v0.1.2", sha))

    def test_one_that_was_merged_at_github_is_left_to_its_own_start(self):
        self.commit({start.CURRENT: current(), "CHANGELOG.md": "new\n"}, committer=start.GITHUB)
        self.assertIsNone(self.decide(self.PULL))

    def test_it_refuses_when_it_cannot_tell_which_it_was(self):
        self.commit({start.CURRENT: current()}, committer=start.GITHUB)
        self.refused("can't tell")                                              # GitHub's commit, no pull request (yet)
        self.refused("can't tell", {**self.PULL, "merged_at": None})            # one that is still open is no merge
        self.git("commit", "-q", "--amend", "--no-edit", committer=LANE)
        self.refused("can't tell", self.PULL)                                   # the other way round

    def test_it_refuses_when_github_does_not_answer(self):
        self.commit({start.CURRENT: current()})
        for error in (SystemExit(1), OSError("no network"), ValueError("no JSON")):
            def api(path, error=error):
                raise error
            with self.assertRaises(start.Refused) as caught:
                start.decide(self.repo, self.before, self.git("rev-parse", "HEAD"), api)
            self.assertIn("GitHub didn't say", str(caught.exception))

    def test_it_refuses_what_no_release_is(self):
        for files, words in (
                ({start.CURRENT: current(), "README.md": "b\n"}, "more than a release does: README.md"),
                ({start.CURRENT: "{"}, "can't be read"), ({start.CURRENT: "[]"}, "can't be read"),
                ({start.CURRENT: current("v0.1.2", "0.1.2", "rc")}, "no release"),
                ({start.CURRENT: current("v0.1.3-rc1")}, "no release"),
                ({start.CURRENT: current("v0.1.2-rc1", "0.1.2", "nightly")}, "no release"),
                ({start.CURRENT: current("v1-rc1", "1")}, "no release")):
            with self.subTest(words=words, files=files):
                self.git("reset", "-q", "--hard", self.before)
                self.commit(files)
                self.refused(words)

    def test_it_refuses_a_tag_that_exists(self):
        self.git("tag", "v0.1.2-rc1")
        self.git("push", "-q", "origin", "v0.1.2-rc1")
        self.commit({start.CURRENT: current()})
        self.refused("v0.1.2-rc1 exists already")

    def test_it_refuses_two_or_none_in_one_push(self):
        self.commit({"README.md": "b\n"})
        self.refused("0 commits")
        self.commit({start.CURRENT: current()})
        self.commit({start.CURRENT: current("v0.1.2-rc2")})
        self.refused("2 commits")

    def test_it_refuses_a_push_it_cannot_follow(self):
        self.commit({start.CURRENT: current()})
        self.refused("names no commit", before="0" * 40)
        self.git("checkout", "-q", "-b", "other", self.before)
        other = self.commit({"README.md": "c\n"})
        self.git("checkout", "-q", "main")
        self.refused("isn't under", before=other)

    def test_a_release_changes_the_files_prepare_commits(self):
        with open(os.path.join(HERE, "prepare.sh"), encoding="utf-8") as handle:
            line = next(line for line in handle if line.startswith("git add CHANGELOG.md"))
        self.assertEqual(set(line.split()[2:]), start.FILES)


class TheWorkflows(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(ROOT, ".github/workflows", name), encoding="utf-8") as handle:
            return yaml.safe_load(handle)

    def test_nothing_starts_a_release_by_a_clock(self):
        self.assertEqual(self.read("release-start.yml")[True], {"push": {"branches": ["main"], "paths": [start.CURRENT]}})
        self.assertEqual(set(self.read("release.yml")[True]), {"pull_request", "workflow_dispatch"})
        self.assertEqual(set(self.read("release-prepare.yml")[True]), {"workflow_dispatch"})

    def test_it_starts_release_only_after_the_decision_and_with_inputs_that_release_has(self):
        decide, begin = self.read("release-start.yml")["jobs"]["start"]["steps"][1:]
        self.assertIn("tools/release/start.py", decide["run"])
        self.assertNotIn("continue-on-error", decide)
        self.assertEqual(begin["if"], "steps.start.outputs.tag != ''")
        given = {word.split("=")[0] for word in begin["run"].split() if "=" in word}
        self.assertEqual(given, {"tag", "ref", "merged", "dry_run"})
        self.assertLessEqual(given, set(self.read("release.yml")[True]["workflow_dispatch"]["inputs"]))
        self.assertIn("dry_run=false", begin["run"])

    def test_a_waiting_release_is_not_replaced_by_it_and_a_red_start_holds_no_release_up(self):
        self.assertNotEqual(self.read("release-start.yml")["concurrency"]["group"], self.read("release.yml")["concurrency"]["group"])
        self.assertIn("release-start", release.IGNORED_WORKFLOWS)


if __name__ == "__main__":
    unittest.main()
