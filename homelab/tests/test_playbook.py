"""playbook.py: a lab playbook run by a bromigos command, told in a few plain lines: no cows, no
timing tables, no banners or recap; what it adds or changes, its own messages, and failures.
The fixtures are ansible-core 2.19's real output under playbook.QUIET_ENV (paths replaced)."""
import os
import subprocess
import unittest

from bromigos_homelab import playbook as P

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "playbook")


def fixture(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as handle:
        return handle.read()


class Quiet(unittest.TestCase):
    def test_no_cows_and_no_timing_callbacks(self):
        env = P.env({"ANSIBLE_CALLBACKS_ENABLED": "profile_tasks", "PATH": "/usr/bin"})
        self.assertEqual(env["ANSIBLE_NOCOWS"], "1")
        self.assertEqual(env["ANSIBLE_CALLBACKS_ENABLED"], "ansible.builtin.default", "never empty: 2.19 stops on that")
        self.assertNotIn("profile_tasks", env["ANSIBLE_CALLBACKS_ENABLED"])
        self.assertEqual((env["ANSIBLE_STDOUT_CALLBACK"], env["ANSIBLE_CALLBACK_RESULT_FORMAT"]), ("default", "json"))
        self.assertEqual(env["PATH"], "/usr/bin")

    def test_a_check_says_what_would_change_its_messages_and_the_failure(self):
        self.assertEqual(P.summarize(fixture("check.out"), check=True), [
            "would change: Vault policy desk-check (localhost)",
            "Say what it adds: adds the policy desk-check-example",
            "failed: Boom on localhost: the role is missing",
        ])

    def test_a_real_run_says_changed(self):
        self.assertEqual(P.summarize(fixture("check.out"))[0], "changed: Vault policy desk-check (localhost)")

    def test_ansibles_own_error_is_said(self):
        said = P.summarize(fixture("error.out"))
        self.assertEqual(len(said), 1)
        self.assertTrue(said[0].startswith("failed: couldn't resolve module/action 'nosuchmodule'."), said)

    def test_nothing_of_the_banners_recap_or_warnings(self):
        text = "\n".join(P.summarize(fixture("check.out"), check=True))
        for noise in ("PLAY", "TASK [", "*****", "RECAP", "WARNING", "ok=", "Origin:", "^ column"):
            self.assertNotIn(noise, text)

    def test_unreachable(self):
        out = "TASK [Gathering Facts] ***\nfatal: [vault-1]: UNREACHABLE! => {\"changed\": false, \"msg\": \"ssh: no route\", \"unreachable\": true}\n"
        self.assertEqual(P.summarize(out), ["couldn't reach it: Gathering Facts on vault-1: ssh: no route"])

    def test_run_passes_the_quiet_env_and_says_only_the_summary(self):
        seen, said = {}, []

        def runner(argv, **kw):
            seen.update(kw, argv=argv)
            return subprocess.CompletedProcess(argv, 2, fixture("check.out"))
        code = P.run(["ansible-playbook", "playbooks/services/vault.yml", "--check"], "/lab/ansible", say=said.append, runner=runner)
        self.assertEqual(code, 2)
        self.assertEqual(seen["env"]["ANSIBLE_NOCOWS"], "1")
        self.assertEqual(seen["cwd"], "/lab/ansible")
        self.assertEqual(said[0], "would change: Vault policy desk-check (localhost)")
        self.assertEqual(len(said), 3)

    def test_an_unrecognised_failure_says_ansibles_last_lines(self):
        said = []
        P.run(["ansible-playbook", "x.yml"], "/", say=said.append,
              runner=lambda argv, **kw: subprocess.CompletedProcess(argv, 4, "something odd\nmore odd\n"))
        self.assertEqual(said, ["something odd", "more odd"])


if __name__ == "__main__":
    unittest.main()
