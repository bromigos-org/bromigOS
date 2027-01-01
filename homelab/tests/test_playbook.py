"""playbook.py: a lab playbook run by a bromigos command, told in a few plain lines: no cows, no
timing tables, no banners or recap; what it adds or changes, its own messages, and failures.
The fixtures are ansible-core 2.19's real output under playbook.QUIET_ENV (paths replaced)."""
import os
import subprocess
import tempfile
import unittest
from unittest import mock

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
        self.assertEqual((env["ANSIBLE_DISPLAY_SKIPPED_HOSTS"], env["PYTHONUNBUFFERED"]), ("true", "1"), "or a task's lines come only at its end")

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

    def test_a_loop_says_every_failed_item_with_its_reason(self):
        """2026-12-27: a loop's failed item was not recognised, so the reason was dropped and
        eight lines of Ansible's recap and source excerpt were shown in its place."""
        self.assertEqual(P.summarize(fixture("loop.out")), [
            "Each key's plan: two: ['a'] -> ['a', 'b']",
            "Each key's plan: 2 with no change",
            "changed: Set each key's list (localhost, two)",
            "changed: Set each key's list (localhost, three)",
            "changed: Set each hidden one (localhost)",
            "failed: Every one is right (two) on localhost: two: its value does not open it",
            "failed: Every one is right (four) on localhost: four: its value does not open it",
        ])

    def test_a_failed_loop_shows_its_reason_and_none_of_ansibles_last_lines(self):
        said = []
        code = P.run(["ansible-playbook", "x.yml", "--check"], "/", say=said.append,
                     runner=lambda argv, **kw: subprocess.CompletedProcess(argv, 2, fixture("loop.out")))
        self.assertEqual(code, 2)
        self.assertEqual(said, P.summarize(fixture("loop.out"), check=True))
        self.assertEqual(said[-1], "failed: Every one is right (four) on localhost: four: its value does not open it")

    def test_a_hidden_loops_failure_names_the_task_and_nothing_of_the_item(self):
        self.assertEqual(P.summarize(fixture("loop-hidden.out")), ["failed: A hidden one on localhost"])

    def test_items_that_did_not_fail_never_flood_the_screen(self):
        for state, first in (("changed", "changed: Many (localhost, key-0)"), ("ok", "Many: key-0: made")):
            with self.subTest(state=state):
                out = "TASK [Many] ***\n" + "".join(
                    f'{state}: [localhost] => (item=key-{n})' + (' => {\n    "msg": "key-%d: made"\n}\n' % n if state == "ok" else "\n") for n in range(40))
                out += "".join(f'failed: [localhost] (item=bad-{n}) => {{"msg": "no {n}"}}\n' for n in range(12))
                said = P.summarize(out + "TASK [Next] ***\nchanged: [localhost]\n")
                self.assertEqual(said[0], first)
                self.assertEqual(sum(s.startswith("failed: Many (bad-") for s in said), 12, "a failure is never left out")
                self.assertEqual(said[-2:], ["Many: and 32 more", "changed: Next (localhost)"])
                self.assertEqual(len(said), 8 + 12 + 2)

    def test_items_without_a_change_are_counted_however_long_their_message(self):
        """The gateway keys' lists are far longer than the line that is said of them."""
        models = [f"a-model-with-a-long-name-{n}" for n in range(30)]
        out = "TASK [What changes] ***\n" + "".join(
            f'ok: [localhost] => (item=key-{n}) => {{\n    "msg": "key-{n}: {models} -> {models}{" (no change)" if n else ""}"\n}}\n' for n in range(20))
        said = P.summarize(out)
        self.assertEqual(len(said), 2)
        self.assertTrue(said[0].startswith("What changes: key-0: ['a-model"))
        self.assertLessEqual(len(said[0]), 420)
        self.assertEqual(said[1], "What changes: 19 with no change")

    def test_a_loop_of_assertions_that_hold_says_nothing(self):
        out = "TASK [Right] ***\n" + "".join(f"ok: [localhost] => (item=key-{n})\n" for n in range(40))
        self.assertEqual(P.summarize(out), [])

    def test_a_delegated_and_an_unreachable_item(self):
        out = ('TASK [T] ***\nfailed: [web-1 -> store-1(192.0.2.4)] (item=a) => {"msg": "no room"}\n'
               'fatal: [web-1 -> store-1]: FAILED! => {"msg": "stopped"}\n'
               'failed: [web-1] (item=b) => {\n    "msg": "over (two) => lines"\n}\n')
        self.assertEqual(P.summarize(out), ["failed: T (a) on web-1: no room", "failed: T on web-1: stopped",
                                            "failed: T (b) on web-1: over (two) => lines"])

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

    def test_what_is_said_as_it_goes_is_what_is_said_at_the_end(self):
        for name in sorted(os.listdir(HERE)):
            for check in (False, True):
                live, end = [], []
                code = P.run(["cat", os.path.join(HERE, name)], HERE, say=live.append, check=check)
                P.run(["x"], HERE, say=end.append, check=check, runner=lambda argv, **kw: subprocess.CompletedProcess(argv, 0, fixture(name)))
                self.assertEqual((code, live), (0, end), name)

    def test_a_tasks_lines_come_before_the_next_task_is_over(self):
        with tempfile.TemporaryDirectory() as d:
            heard, said = os.path.join(d, "heard"), []

            def say(line):
                said.append(line)
                open(heard, "w").close()
            # The second task ends only once the first one's line was said.
            code = P.run(["sh", "-c", """echo 'TASK [Look] ***'; echo 'ok: [localhost] => {"msg": "This can take a while."}'; echo 'TASK [Wait] ***'
                          n=0; while [ ! -e heard ] && [ $n -lt 600 ]; do sleep 0.1; n=$((n+1)); done; [ -e heard ] || exit 9
                          echo 'changed: [localhost]'"""], d, say=say)
            self.assertEqual((code, said), (0, ["Look: This can take a while.", "changed: Wait (localhost)"]))

    def shell(self, script, **how):
        said = []
        code, output = P.run_kept(["sh", "-c", script], "/", say=said.append, **how)
        return code, said, output

    def test_a_long_task_says_what_it_is_at_though_ansible_prints_nothing(self):
        code, said, _ = self.shell("echo 'TASK [Copy it all] ***'; sleep 2; echo 'changed: [localhost]'", every=0.3)
        self.assertEqual((code, said[-1]), (0, "changed: Copy it all (localhost)"))
        self.assertEqual(set(said[:-1]), {"still at it: Copy it all"})
        self.assertEqual(self.shell("echo 'TASK [Copy it all] ***'; echo 'ok: [localhost]'")[1], [], "nothing within the minute")

    def test_a_task_that_looks_again_says_how_often_it_still_will(self):
        again = "echo 'FAILED - RETRYING: [localhost]: vault : Until it was (%d retries left).'; sleep 1; "
        code, said, _ = self.shell("echo 'TASK [Until it was] ***'; " + again % 2 + again % 1 + "echo 'ok: [localhost]'; echo 'TASK [Next] ***'; sleep 1", every=0.3)
        self.assertEqual((code, set(said)), (0, {"still at it: Until it was (it looks up to 2 more times)", "still at it: Until it was (it looks up to 1 more times)", "still at it: Next"}))

    def test_a_failure_without_a_reason_repeats_nothing(self):
        told = "echo 'PLAY [x] ***'; echo 'TASK [A] ***'; echo 'changed: [localhost] => {'; echo '    \"msg\": \"made\"'; echo '}'; "
        for last, code, words in (("echo 'no such play: x.yml'; exit 3", 3, "no such play: x.yml"),
                                  ("echo 'PLAY RECAP ***'; echo 'localhost : ok=1 changed=1'; exit 3", 3, "failed: sh ended with 3 and gave no reason"),
                                  ("kill $$", -15, "failed: sh ended with -15 and gave no reason")):
            self.assertEqual(self.shell(told + last)[:2], (code, ["changed: A (localhost): made", words]))

    def test_a_skipped_task_is_not_said(self):
        skipped = "echo 'TASK [Not here] ***'; echo 'skipping: [localhost]'; echo 'skipping: [localhost] => (item=a) '; "
        self.assertEqual(self.shell(skipped + "echo 'PLAY RECAP ***'")[1], [])
        self.assertEqual(self.shell(skipped + "echo 'odd'; exit 1")[1], ["odd"])

    def test_a_result_cut_off_hides_nothing_that_comes_after_it(self):
        code, said, _ = self.shell("""echo 'TASK [A] ***'; echo 'ok: [localhost] => {'; echo '    "msg": "a",'; echo 'TASK [B] ***'; echo 'changed: [localhost]'""")
        self.assertEqual((code, said), (0, ["A: (its answer was cut off)", "changed: B (localhost)"]))

    def test_a_broken_answer_is_never_shown_as_it_is(self):
        for body in ('{"msg": "x", "invocation": {"password": "hunter2"}', '{\\n  "password": "hunter2"\\n'):
            code, said, _ = self.shell(f"""echo 'TASK [A] ***'; printf 'fatal: [h]: FAILED! => %b\\n' '{body}'; echo 'PLAY RECAP ***'; exit 2""")
            self.assertEqual((code, said), (2, ["failed: A on h: (its answer was cut off)"]))

    def test_nothing_key_like_is_shown_by_any_command(self):
        key = "hvs." + "CAESIabcdefgh"
        for script in (f"echo 'the token is {key}'; exit 3", f"""echo 'TASK [T] ***'; echo 'fatal: [h]: FAILED! => {{"msg": "{key} is refused"}}'; exit 2"""):
            _, said, output = self.shell(script)
            self.assertTrue(said and "[hidden]" in said[0] and key not in "".join(said) and key in output)
        self.assertEqual(P.hide("-----BEGIN PRIVATE KEY-----"), "[hidden]")

    def test_a_pipe_that_breaks_keeps_what_came_and_the_exit_code(self):
        class Broken:
            def __iter__(self):
                yield "TASK [A] ***\n"
                yield "changed: [localhost]\n"
                raise OSError("gone")

        said, ended = [], mock.MagicMock(stdout=Broken(), returncode=4)
        with mock.patch.object(P.subprocess, "Popen", return_value=ended):
            self.assertEqual(P.run(["x"], "/", say=said.append), 4)
        self.assertEqual(said, ["changed: A (localhost)", "failed: x ended with 4 and gave no reason"])

    def test_a_command_that_is_not_there(self):
        said = []
        self.assertEqual(P.run(["no-such-ansible"], "/", say=said.append), 127)
        self.assertEqual(said, ["failed: couldn't start no-such-ansible (FileNotFoundError)"])


if __name__ == "__main__":
    unittest.main()
