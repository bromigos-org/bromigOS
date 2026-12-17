"""`bromigos lab nas shares` (labnas.py): the lab's NAS shares playbook, checked first and run
with the person's own Vault login, against a stand-in lab repository and a stand-in runner that
writes down each playbook run it was asked for. Nothing reaches a real NAS, Vault or playbook."""
import contextlib
import io
import os
import tempfile
import unittest

from bromigos_homelab import labnas as N
from bromigos_homelab import labvault as V


class Runner:
    def __init__(self, codes=None):
        self.ran, self.codes = [], list(codes or [])

    def __call__(self, args, cwd):
        self.ran.append((args, cwd))
        return self.codes.pop(0) if self.codes else 0


class Shares(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(tempfile.TemporaryDirectory())
        self.homelab = os.path.join(self.root, "homelab")
        self.ansible = os.path.join(self.homelab, "ansible")
        os.makedirs(os.path.join(self.ansible, "playbooks", "maintenance"))
        with open(os.path.join(self.ansible, N.PLAYBOOK), "w") as handle:
            handle.write("---\n- hosts: localhost\n")
        self.home = os.path.join(self.root, "home")
        os.makedirs(self.home)
        with open(os.path.join(self.home, ".vault-token"), "w") as handle:
            handle.write("hvs.secret-token-value\n")
        self.runner = Runner()

    def shares(self, *argv, environ=None, which=lambda tool: "/usr/bin/" + tool, fetch=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = N.shares([*argv, *(() if fetch else ("--homelab", self.homelab))], run=self.runner, which=which, fetch=fetch,
                                environ=environ if environ is not None else {}, home=self.home)
            except N.Stop as stop:
                code = stop.code
                print("STOP", stop.words)
        return code, out.getvalue()

    def test_without_apply_only_the_check(self):
        code, said = self.shares()
        self.assertEqual(code, N.OK, said)
        self.assertEqual(self.runner.ran, [(["ansible-playbook", N.PLAYBOOK, "--check"], self.ansible)])
        self.assertIn("changing nothing", said)
        self.assertIn("ready: run it again with --apply", said)
        self.assertIn("your own Vault login, from ~/.vault-token", said)
        self.assertNotIn("hvs.secret-token-value", said)

    def test_apply_checks_makes_and_checks_again(self):
        code, said = self.shares("--apply", environ={"VAULT_TOKEN": "hvs.from-env"})
        self.assertEqual(code, N.OK, said)
        self.assertEqual([args for args, _ in self.runner.ran],
                         [["ansible-playbook", N.PLAYBOOK, "--check"], ["ansible-playbook", N.PLAYBOOK], ["ansible-playbook", N.PLAYBOOK, "--check"]])
        self.assertIn("from $VAULT_TOKEN", said)
        self.assertNotIn("hvs.from-env", said)
        self.assertIn("done: the declared shares are made and exported", said)

    def test_a_failed_check_makes_nothing(self):
        self.runner.codes = [2]
        code, said = self.shares("--apply")
        self.assertEqual((code, len(self.runner.ran)), (N.FAILED, 1))
        self.assertIn("nothing was made", said)

    def test_a_failed_run_is_said(self):
        self.runner.codes = [0, 1]
        code, said = self.shares("--apply")
        self.assertEqual((code, len(self.runner.ran)), (N.FAILED, 2))
        self.assertIn("the playbook failed", said)

    def test_a_lab_repository_without_the_play_is_said(self):
        os.remove(os.path.join(self.ansible, N.PLAYBOOK))
        code, said = self.shares("--apply")
        self.assertEqual(code, N.MISSING)
        self.assertIn("has no ansible/playbooks/maintenance/nas-shares.yml", said)
        self.assertEqual(self.runner.ran, [])

    def test_no_vault_login_and_no_ansible_stop_before_anything_runs(self):
        self.assertEqual(self.shares(which=lambda tool: None)[0], N.MISSING)
        os.remove(os.path.join(self.home, ".vault-token"))
        code, said = self.shares("--apply")
        self.assertEqual(code, N.MISSING)
        self.assertIn("vault login", said)
        self.assertEqual(self.runner.ran, [])

    def test_bad_options(self):
        for argv in (["--force"], ["k8s_x"]):
            self.assertEqual(self.shares(*argv)[0], N.BAD, argv)
        self.assertEqual(self.runner.ran, [])

    def test_no_path_given_fetches_bromigos_s_own_copy(self):
        asked = []

        def fetch(name, override="", env="", say=print):
            asked.append((name, override, env))
            return self.homelab
        code, said = self.shares(fetch=fetch)
        self.assertEqual(code, N.OK, said)
        self.assertEqual(asked, [("homelab", "", "BROMIGOS_HOMELAB_REPO")])

    def test_main_says_its_one_verb_and_shares_vault_s_stop(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(N.main(["create", "k8s_x"]), N.BAD)
        self.assertIn("the one verb is shares", err.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(N.main(["--help"]), N.OK)
        self.assertIn("bromigos lab nas shares [--apply]", out.getvalue())
        self.assertIs(N.Stop, V.Stop)


if __name__ == "__main__":
    unittest.main()
