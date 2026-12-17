"""`bromigos lab control resize` (labcontrol.py): the checks first, then what stops, then the person's yes, then the lab's
own playbook. Against a stand-in lab repository and a stand-in runner; nothing reaches a real hypervisor, Vault or cluster."""
import contextlib
import io
import os
import tempfile
import unittest
import unittest.mock

from bromigos_homelab import labcontrol as C

CHECK = ["ansible-playbook", C.PLAYBOOK]
GO = [*CHECK, "-e", "go=true"]


class Resize(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(tempfile.TemporaryDirectory())
        self.homelab = os.path.join(self.root, "homelab")
        self.ansible = os.path.join(self.homelab, "ansible")
        os.makedirs(os.path.join(self.ansible, "playbooks", "maintenance"))
        for path in (C.PLAYBOOK, "kubeconfig.yml"):
            with open(os.path.join(self.ansible, path), "w") as handle:
                handle.write("---\n")
        self.home = os.path.join(self.root, "home")
        os.makedirs(self.home)
        with open(os.path.join(self.home, ".vault-token"), "w") as handle:
            handle.write("hvs.secret-token-value\n")
        self.codes, self.did = [], []

    def resize(self, *argv, answer="yes", which=lambda tool: "/usr/bin/" + tool):
        def run(args, cwd):
            self.assertEqual(cwd, self.ansible)
            self.did.append(args)
            return self.codes.pop(0) if self.codes else 0

        def ask(question):
            self.did.append("asked")
            return answer
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = C.resize([*argv, "--homelab", self.homelab], run=run, which=which, environ={}, home=self.home, ask=ask)
            except C.Stop as stop:
                code = stop.code
                print("STOP", stop.words)
        self.assertNotIn("hvs.secret-token-value", out.getvalue())
        return code, out.getvalue()

    def test_without_apply_only_the_checks(self):
        code, said = self.resize()
        self.assertEqual((code, self.did), (C.OK, [CHECK]), said)
        self.assertIn("--apply at a quiet hour", said)

    def test_checks_then_what_stops_then_yes_then_the_playbook(self):
        code, said = self.resize("--apply", answer=" Yes ")
        self.assertEqual((code, self.did), (C.OK, [CHECK, "asked", GO]), said)
        self.assertLess(said.index("This stops the lab's control server"), said.index("done:"))
        self.assertIn("5 to 10 minutes", said)

    def test_no_yes_changes_nothing(self):
        for answer in ("", "y", "no"):
            self.did = []
            code, said = self.resize("--apply", answer=answer)
            self.assertEqual((code, self.did), (C.FAILED, [CHECK, "asked"]), answer)
            self.assertIn("nothing was changed", said)

    def test_a_check_that_holds_it_back_asks_nothing(self):
        self.codes = [2]
        code, said = self.resize("--apply")
        self.assertEqual((code, self.did), (C.FAILED, [CHECK]))
        self.assertIn("Nothing was changed", said)

    def test_a_failure_points_at_the_playbook_s_own_words(self):
        self.codes = [0, 2]
        code, said = self.resize("--apply")
        self.assertEqual(code, C.FAILED)
        self.assertIn("say whether the lab is back", said)

    def test_nobody_at_the_keyboard_is_no_yes(self):
        with open(os.devnull) as nobody, unittest.mock.patch("sys.stdin", nobody):
            self.assertEqual(C.asked("Type yes: "), "")

    def test_what_it_needs_is_said_before_anything_runs(self):
        for tool in ("ansible-playbook", "kubectl"):
            code, said = self.resize("--apply", which=lambda t, gone=tool: None if t == gone else "/usr/bin/" + t)
            self.assertEqual((code, self.did), (C.MISSING, []))
            self.assertIn(tool, said)
        os.remove(os.path.join(self.ansible, C.PLAYBOOK))
        code, said = self.resize("--apply")
        self.assertEqual((code, self.did), (C.MISSING, []))
        self.assertIn("control-server-resize.yml", said)

    def test_a_wrong_word_is_refused(self):
        self.assertEqual(self.resize("--now")[0], C.BAD)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(C.main(["reboot"]), C.BAD)


if __name__ == "__main__":
    unittest.main()
