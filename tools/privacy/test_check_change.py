"""check_change.py: a change that names the lab is refused, wherever the name is, and never repeated."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_change as C  # noqa: E402

NAMES = "# made up\n\\bmill-[a-z]+\\b\n\\bmillpond\\.local\\b\n"     # no lab's names, only the form


class Change(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir, self.was = t.name, os.getcwd()
        os.chdir(t.name)
        self.addCleanup(os.chdir, self.was)
        self.git("init", "-q", "-b", "main")
        self.base = self.commit({"old.md": "mill-old was always here\n"}, "start")

    def git(self, *a):
        who = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        return subprocess.run(["git", *who, *a], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, files, message):
        for p, text in files.items():
            with open(p, "w") as f:
                f.write(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def check(self, *more, names=NAMES, pr=None):
        if pr is not None:
            with open(os.path.join(self.dir, ".git", "event.json"), "w") as f:
                json.dump({"pull_request": pr}, f)
            more += ("--event", os.path.join(self.dir, ".git", "event.json"))
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"LAB_NAMES": names, "BROMIGOS_PRIVATE_CONFIG": "/nonexistent"}), \
                contextlib.redirect_stdout(out):
            code = C.main([self.base, "HEAD", *more])
        return code, out.getvalue()

    def test_a_clean_change_passes_though_main_holds_a_name(self):
        self.commit({"old.md": "mill-old was always here\nand more\n", "new.md": "the control server\n"}, "fine")
        code, said = self.check(pr={"title": "Fine", "body": None, "head": {"ref": "fine"}})
        self.assertEqual(code, 0, said)

    def test_a_name_in_a_line_is_refused_by_place_and_not_repeated(self):
        self.commit({"a.py": "x = 1\nhost = 'Mill-Control'\n"}, "fine")
        code, said = self.check()
        self.assertEqual(code, 1)
        self.assertIn("a.py:2: a name of the lab (line 2 of the private list)", said)
        self.assertNotIn("mill-", said.lower())

    def test_a_name_in_a_later_undone_commit_s_message_is_refused(self):
        self.commit({"a.md": "x\n"}, "stop mill-control first")
        self.assertIn("the message of commit", self.check()[1])

    def test_a_name_in_a_file_s_name_is_refused(self):
        self.commit({"mill-control-resize.yml": "x\n"}, "fine")
        self.assertIn("the name of a file:1", self.check()[1])

    def test_names_in_the_pull_request_s_own_words_are_refused(self):
        self.commit({"a.md": "x\n"}, "fine")
        for pr, where in (({"title": "Resize mill-control"}, "title:1"), ({"body": "ok\nopen millpond.local"}, "text:2"),
                          ({"head": {"ref": "mill-control-resize"}}, "the branch's name:1")):
            code, said = self.check(pr=pr)
            self.assertEqual(code, 1, where)
            self.assertIn(where, said)

    def test_a_line_that_looks_like_a_diff_header_is_still_read(self):
        self.commit({"a.md": "++ b/mill-control\n"}, "fine")
        self.assertIn("a.md:1:", self.check()[1])

    def test_the_mark_excuses_a_shape_but_never_a_name(self):
        address = ".".join(("10", "1", "2", "3"))
        self.commit({"a.md": f"{address}\n"}, "fine")
        self.assertIn("a.md:1: private IPv4 address", self.check()[1])
        self.commit({"a.md": f"{address}  # privacy: allow\n"}, "fine")
        self.assertEqual(self.check()[0], 0)
        self.commit({"a.md": "mill-control  # privacy: allow\n"}, "fine")
        self.assertEqual(self.check()[0], 1)

    def test_no_list_is_not_a_pass_where_one_is_due(self):
        self.commit({"a.md": "x\n"}, "fine")
        self.assertEqual(self.check("--need-names", names="# empty\n")[0], 2)
        code, said = self.check(names="")
        self.assertEqual(code, 0)
        self.assertIn("the lab's names were not checked", said)

    def test_a_broken_line_of_the_list_stops_it_without_showing_it(self):
        self.commit({"a.md": "x\n"}, "fine")
        with self.assertRaises(SystemExit) as e:
            self.check(names="mill-(\n")
        self.assertNotIn("mill", str(e.exception))


if __name__ == "__main__":
    unittest.main()
