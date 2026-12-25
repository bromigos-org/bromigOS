"""Tests for a release's tags (tag.sh, ask_tag.py): pushed on GitHub, asked for on our own git server.
A stand-in answers; nothing reaches a network."""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ask_tag  # noqa: E402

COMMIT = "a" * 40
WANTED = ("example/app", "v1.2.3", COMMIT)
GOOD = {"schema": 1, "repository": "example/app", "tag": "v1.2.3", "commit": COMMIT, "did": "made"}
ENV = {"RELEASE_TAG_BROKER": "https://tags.example/", "ACTIONS_ID_TOKEN_REQUEST_URL": "https://runner.example/token?v=1", "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "runner-word"}


class Asks(unittest.TestCase):
    def go(self, *answers, env=None, tokens=True):
        self.asked, waits, answers = [], [], list(answers)

        def call(request):
            if request.full_url.startswith("https://runner.example/"):
                self.assertEqual(request.full_url, "https://runner.example/token?v=1&audience=https%3A%2F%2Ftags.example")
                self.assertEqual(request.headers["Authorization"], "Bearer runner-word")
                return (200, {"value": f"head.body.{len(self.asked)}"}) if tokens else (500, {})
            self.asked.append((request.full_url, request.get_method(), json.loads(request.data), request.headers["Authorization"]))
            return answers.pop(0)
        out = io.StringIO()
        with mock.patch.dict(os.environ, ENV if env is None else env, clear=True), mock.patch.object(ask_tag, "call", call), mock.patch.object(ask_tag.time, "sleep", waits.append), contextlib.redirect_stdout(out):
            code = ask_tag.main(list(WANTED))
        self.waits = waits
        said = "\n".join(line for line in out.getvalue().splitlines() if not line.startswith("::add-mask::"))
        self.assertNotRegex(said, r"head\.body|runner-word")
        return code, said

    def test_it_asks_for_this_tag_with_a_token_of_its_own(self):
        self.assertEqual(self.go((200, GOOD)), (0, "release: example/app: v1.2.3 is on aaaaaaa"))
        self.assertEqual(self.asked, [("https://tags.example/v1/forge/tag", "POST", {"schema": 1, "repository": "example/app", "tag": "v1.2.3", "commit": COMMIT}, "Bearer head.body.0")])
        self.assertEqual(self.go((200, {**GOOD, "did": "there"}))[1], "release: example/app: v1.2.3 is on aaaaaaa already")

    def test_no_answer_is_asked_again_with_a_new_token(self):
        self.assertEqual(self.go((0, {}), (503, {}), (502, {}), (200, GOOD))[0], 0)
        self.assertEqual([bearer for *_, bearer in self.asked], [f"Bearer head.body.{n}" for n in range(4)])
        code, said = self.go(*[(503, {})] * len(ask_tag.WAITS))
        self.assertEqual((code, len(self.asked)), (1, len(ask_tag.WAITS)))
        self.assertIn("goes on from here", said)
        self.assertGreaterEqual(sum(self.waits), 120)

    def test_a_refusal_is_final(self):
        for answer, words in (*(((409, {"error": "refused", "reason": reason}), text) for reason, text in ask_tag.WHY.items()), ((409, {}), "refused"), ((409, {"reason": ["x"]}), "refused"), *(((status, {}), "may not ask") for status in (400, 401, 403, 404))):
            code, said = self.go(answer)
            self.assertEqual((code, len(self.asked)), (1, 1), answer)
            self.assertTrue(said.startswith("::error::example/app: no tag v1.2.3 on aaaaaaa: ") and words in said, said)

    def test_an_answer_about_another_tag_is_no_tag(self):
        for change in ({"tag": "v1.2.4"}, {"commit": "b" * 40}, {"repository": "example/other"}, {"did": "maybe"}):
            self.assertEqual(self.go((200, {**GOOD, **change}))[0], 1, change)
        self.assertEqual(self.go((200, {}))[0], 1)

    def test_without_what_it_needs_nothing_is_asked(self):
        for change in ({"RELEASE_TAG_BROKER": ""}, {"RELEASE_TAG_BROKER": "http://tags.example"}, {"ACTIONS_ID_TOKEN_REQUEST_URL": ""}, {"ACTIONS_ID_TOKEN_REQUEST_URL": "http://runner.example"}):
            self.assertEqual((self.go(env={**ENV, **change})[0], self.asked), (1, []), change)
        self.assertEqual((self.go(tokens=False)[0], self.asked), (1, []))


class Tags(unittest.TestCase):
    """tag.sh on a throwaway repository and its remote."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.env = {"PATH": os.environ["PATH"], "HOME": folder.name, "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.org"}
        self.git("init", "-q", "--bare", str(self.dir / "remote"))
        self.git("init", "-q", "-b", "main", str(self.dir / "app"))
        self.git("-C", str(self.dir / "app"), "remote", "add", "origin", str(self.dir / "remote"))
        self.git("-C", str(self.dir / "app"), "commit", "-q", "--allow-empty", "-m", "x")
        self.commit = self.git("-C", str(self.dir / "app"), "rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.run(["git", *args], env=self.env, check=True, capture_output=True, text=True).stdout.strip()

    def tag(self, **env):
        return subprocess.run([str(HERE / "tag.sh"), str(self.dir / "app"), "example/app", "v1.2.3", self.commit, "the notes"], env={**self.env, **env}, capture_output=True, text=True)

    def remote_tags(self):
        return self.git("--git-dir", str(self.dir / "remote"), "for-each-ref", "--format=%(objecttype) %(refname:short) %(contents:subject) %(*objectname)")

    def test_on_github_it_is_pushed(self):
        self.assertEqual(self.tag().returncode, 0)
        self.assertEqual(self.remote_tags(), f"tag v1.2.3 the notes {self.commit}")

    def test_with_the_service_named_nothing_is_ever_pushed(self):
        done = self.tag(RELEASE_TAG_BROKER="https://tags.example")
        self.assertEqual((done.returncode, self.remote_tags(), self.git("-C", str(self.dir / "app"), "tag")), (1, "", ""))
        self.assertIn("id-token: write", done.stdout)

    def test_no_release_script_pushes_a_tag_itself(self):
        for name, count in (("cut.sh", 2), ("promote.sh", 2)):
            text = re.sub(r"(?m)^\s*#.*$", "", (HERE / name).read_text())
            self.assertEqual(re.findall(r'act "\$root/tools/release/tag\.sh" "\$(?:vdir|root)" bromigos-org/(\w+) "\$tag" "\$\w+" "', text), ["vector", "bromigOS"][:count], name)
            self.assertNotRegex(text, r"\btag -a\b|push[^\n]*refs/tags", name)


if __name__ == "__main__":
    unittest.main()
