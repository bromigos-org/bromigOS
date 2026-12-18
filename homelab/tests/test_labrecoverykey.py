"""`bromigos lab recovery-key` (labrecoverykey.py): against a stand-in lab repository and person, and
once for real, in a terminal of its own with age's own key maker. No real lab or key is touched."""
import contextlib
import io
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from bromigos_homelab import labrecoverykey as K
from bromigos_homelab.labvault import Stop

SECRET = "AGE-SECRET-KEY-1" + "QPZRY9X8" * 7 + "GF"
PUB = {n: "age1" + (n * 58) for n in "acdef"}


class Person:
    """Answers in order. An answer may be a function of everything shown so far."""

    def __init__(self, *answers):
        self.answers, self.shown, self.on = list(answers), "", False

    def write(self, words):
        self.shown += words + "\n"
        if SECRET in words:
            assert self.on, "the key is only ever on the screen of its own"

    def ask(self, words):
        self.shown += words
        if not self.answers:
            raise KeyboardInterrupt
        return self.answers.pop(0)

    def screen(self, on):
        self.on = on

    def clear(self):
        pass


class RecoveryKey(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(tempfile.TemporaryDirectory())
        self.homelab = os.path.join(self.root, "homelab")
        self.file = os.path.join(self.homelab, K.RECIPIENTS)
        os.makedirs(os.path.dirname(self.file))
        self.made = []

    def have(self, *keys):
        with open(self.file, "w") as handle:
            handle.write("# who can open a backup\n" + "".join(k + "\n" for k in keys))

    def go(self, *argv, person=None, recording="", new="a"):
        person = person or Person("", SECRET[-8:])

        def keygen(args, **_):
            self.made.append(args)
            return subprocess.CompletedProcess(args, 0, f"# public key: {PUB[new]}\n{SECRET}\n")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = K.recovery_key(list(argv), tty=person, fetch=lambda name, override, env, say: self.homelab,
                                      environ={"HOME": self.root}, which=lambda tool: tool, run=keygen, recording=lambda env: recording)
            except Stop as stop:
                code = stop.code
                err.write(stop.words)
        self.assertNotIn(SECRET[-8:], out.getvalue() + err.getvalue())
        for folder, _, files in os.walk(self.root):
            for name in files:
                with open(os.path.join(folder, name)) as handle:
                    self.assertNotIn("SECRET-KEY", handle.read())
        return code, out.getvalue(), err.getvalue(), person

    def test_the_public_key_alone_is_printed_and_only_after_the_key_came_back(self):
        code, out, err, person = self.go()
        self.assertEqual((code, out), (0, PUB["a"] + "\n"))
        self.assertIn(SECRET, person.shown)
        self.assertIn("--second", err)

    def test_the_classic_kind_from_a_new_age_and_from_one_without_the_option(self):
        ran = []

        def old(args, **_):
            ran.append(args)
            return subprocess.CompletedProcess(args, 2 if len(args) > 1 else 0, "" if len(args) > 1 else f"# public key: {PUB['a']}\n{SECRET}\n")
        self.assertEqual(K.make(old), (SECRET, PUB["a"]))
        self.assertEqual(ran[0], ["age-keygen", "-pq=false"])
        post_quantum = f"# public key: age1pq1{'q' * 1953}\nAGE-SECRET-KEY-PQ-1{'Q' * 58}\n"
        with self.assertRaises(Stop):
            K.make(lambda args, **_: subprocess.CompletedProcess(args, 0, post_quantum))

    def test_wrong_characters_show_it_again_and_after_three_nothing_was_made(self):
        wrong = ["", "NOTTHEM1", ""]
        self.assertEqual(self.go(person=Person(*wrong, "", SECRET[-8:].lower()))[0], 0)
        os.remove(K.state_file({"HOME": self.root}))
        code, out, _, _ = self.go(person=Person(*wrong, *wrong, "", "NOTTHEM1"))
        self.assertEqual((code, out), (1, ""))
        self.assertFalse(os.path.exists(K.state_file({"HOME": self.root})))

    def test_a_key_that_is_there_is_kept_also_before_the_repository_has_it(self):
        self.have(PUB["c"])
        code, out, err, _ = self.go()
        self.assertEqual((code, out, self.made), (1, "", []))
        self.assertIn(PUB["c"], err)
        self.have()
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(self.go(new="d")[:2], (1, ""))

    def test_replacing_asks_twice(self):
        self.have(PUB["c"], PUB["d"])
        for answers in (("yes",), ("replace", "aaaa")):
            self.assertEqual(self.go("--replace", person=Person(*answers))[:2], (1, ""))
        self.assertEqual(self.made, [])
        self.assertEqual(self.go("--replace", "--homelab", self.homelab, person=Person("replace", "cccc", "", SECRET[-8:]))[0], 0)
        with open(self.file) as handle:
            self.assertEqual(handle.read(), f"# who can open a backup\n{PUB['a']}\n{PUB['d']}\n")

    def test_a_second_key_needs_a_first_and_stands_beside_it(self):
        self.have()
        self.assertEqual(self.go("--second")[0], 1)
        self.have(PUB["c"])
        self.assertEqual(self.go("--second", "--homelab", self.homelab)[0], 0)
        self.assertEqual(K.named(self.file), [PUB["c"], PUB["a"]])

    def test_a_recorded_terminal_is_said_and_asked_about_before_any_key(self):
        code, out, _, person = self.go(recording="$CLAUDECODE is set", person=Person("yes"))
        self.assertEqual((code, out, self.made), (1, "", []))
        self.assertIn("may be recorded ($CLAUDECODE is set)", person.shown)
        self.assertEqual(self.go(recording="x", person=Person("show it here", "", SECRET[-8:]))[0], 0)

    def test_it_knows_an_ai_session_by_its_mark_or_by_its_program(self):
        self.assertIn("CLAUDECODE", K.recorder({"CLAUDECODE": "1"}))
        proc = os.path.join(self.root, "proc")
        for pid, name, parent in ((9, "zsh", 7), (7, "a (b) c", 5), (5, "codex", 1), (3, "zsh", 1)):
            os.makedirs(os.path.join(proc, str(pid)))
            with open(os.path.join(proc, str(pid), "stat"), "w") as handle:
                handle.write(f"{pid} ({name}) S {parent} 0 0")
        self.assertIn("codex", K.recorder({}, proc, 9))
        self.assertEqual(K.recorder({}, proc, 3), "")

    @unittest.skipUnless(shutil.which("age-keygen"), "needs age")
    def test_for_real_in_a_terminal(self):
        self.have()
        read, write = os.pipe()
        pid, tty = pty.fork()
        if pid == 0:
            try:
                os.dup2(write, 1)
                sys.stdout = open(1, "w", closefd=False)        # pytest has its own there
                os.environ.update(HOME=self.root, XDG_STATE_HOME=os.path.join(self.root, "state"))
                K.recorder = lambda env: ""         # whoever runs the tests may be one
                code = K.main(["--homelab", self.homelab])
                sys.stdout.flush()
                os._exit(code)
            except BaseException:
                os._exit(99)
        os.close(write)
        shown, sent, until = "", 0, time.monotonic() + 30
        while time.monotonic() < until:
            if select.select([tty], [], [], 0.2)[0]:
                try:
                    shown += os.read(tty, 65536).decode()
                except OSError:
                    break
            if sent == 0 and "press Enter" in shown:
                os.write(tty, b"\n")
                sent = 1
            elif sent == 1 and "last 8 characters" in shown:
                os.write(tty, K.PRIVATE.search(shown).group()[-8:].encode() + b"\n")
                sent = 2
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), 0, re.sub("AGE-SECRET.*", "", shown))
        out = os.read(read, 65536).decode()
        os.close(read)
        os.close(tty)
        private = K.PRIVATE.search(shown).group()
        self.assertEqual(out.strip(), K.named(self.file)[0])
        public = subprocess.run(["age-keygen", "-y"], input=private, capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(out.strip(), public)
        self.assertLess(shown.index("\033[?1049h"), shown.index(private))
        self.assertLess(shown.rindex(private), shown.rindex("\033[?1049l"))


if __name__ == "__main__":
    unittest.main()
