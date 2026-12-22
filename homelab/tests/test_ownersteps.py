"""`bromigos owner-steps` (ownersteps.py), the command itself on a terminal of its own: real git against
stand-in repositories in a folder, a stand-in Vault, stand-in `vault` and `gcloud`, and stand-in steps
that write down what they did. Nothing reaches a real lab, Vault or Google."""
import json
import os
import pty
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import termios
import time
import unittest
import unittest.mock

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "bromigos-owner-steps")
STEP = """#!/bin/sh
# a stand-in step: $did/NAME is the thing it makes
name={name}
if [ -e "$STANDIN/$name" ]; then echo "Already as wanted. Nothing to change."; exit 0; fi
if [ "$1" != --apply ]; then echo "now: no $name"; echo "want: a $name"; {dry}
  exit 0; fi
{apply}
touch "$STANDIN/$name"; echo "Made and read back. To undo it: rm $name"
"""


class OwnerSteps(unittest.TestCase):
    def setUp(self):
        self.root = self.enterContext(tempfile.TemporaryDirectory())
        self.home, self.did, self.tools = (os.path.join(self.root, name) for name in ("home", "did", "tools"))
        for folder in (self.home, self.did, self.tools):
            os.makedirs(folder)
        self.write("overlay.json", json.dumps({"repos": {"default": f"file://{self.root}/origin"},
                                               "endpoints": {"vault": "https://vault.example.com"}}))
        # each says it was asked, then signs in (unless told not to)
        self.write("tools/vault", '#!/bin/sh\n[ "$VAULT_ADDR" = https://vault.example.com ] || exit 9\n'
                   'if [ "$1" = token ]; then [ "${VAULT_TOKEN:-$(cat "$HOME/.vault-token")}" = good-token ]; exit; fi\n'
                   'echo "vault $*" >> "$STANDIN/logins"\n[ -n "$NO_VAULT" ] && exit 1\n'
                   '[ -n "$HIDDEN" ] && { stty -echo; echo hidden; read -r x; }\n'
                   'printf good-token > "$HOME/.vault-token"\n', 0o755)
        self.write("tools/gcloud", '#!/bin/sh\ncase "$*" in *print-access-token*) [ -e "$HOME/google" ];;\n'
                   '*) echo "gcloud $*" >> "$STANDIN/logins"; touch "$HOME/google";; esac\n', 0o755)
        self.env = {"PATH": f"{self.tools}:{os.environ['PATH']}", "HOME": self.home, "STANDIN": self.did, "TERM": "dumb",
                    "XDG_CACHE_HOME": os.path.join(self.home, ".cache"), "COLUMNS": "92",
                    "BROMIGOS_PRIVATE_CONFIG": os.path.join(self.root, "overlay.json"), "GIT_CONFIG_GLOBAL": "/dev/null",
                    **{f"GIT_{who}_{what}": "standin@example.com" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}}
        self.steps = []
        self.repo("homelab")

    def write(self, path, text, mode=0o644):
        path = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(path, mode)

    def git(self, repo, *args):
        return subprocess.run(["git", *args], cwd=os.path.join(self.root, "origin", f"{repo}.git"), env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def repo(self, name):
        os.makedirs(os.path.join(self.root, "origin", f"{name}.git"))
        self.git(name, "init", "--quiet", "-b", "trunk")

    def step(self, name, repo="homelab", needs=(), dry="", apply="", script=None, title=""):
        self.write(f"origin/{repo}.git/scripts/{name}.sh", script or STEP.format(name=name, dry=dry, apply=apply), 0o755)
        self.steps.append({"title": title or f"Make the {name}", "why": f"So there is a {name}.", "repo": repo,
                           "script": f"scripts/{name}.sh", "needs": list(needs)})

    def merge(self, repo="homelab"):
        self.write("origin/homelab.git/owner-steps/first.json",
                   json.dumps({"title": "Set the lab up", "google_account": "owner@example.com", "steps": self.steps}))
        for name in {repo, "homelab"}:
            self.git(name, "add", "--all")
            self.git(name, "commit", "--quiet", "--allow-empty", "-m", "merged")

    def run_it(self, answers="", args=("first",), at=None, stderr=None, asked=0, **env):
        """(exit status, the screen) of one run on a terminal, each line of `answers` typed when it is asked for
        (asked: how many questions `at` answers instead).
        at: (words, function), called with the process once when the words are on the screen."""
        master, terminal = pty.openpty()
        self.master = master
        process = subprocess.Popen([sys.executable, BIN, *args], stdin=terminal, stdout=terminal, stderr=stderr or terminal,
                                   env={**self.env, **env}, start_new_session=True)
        os.close(terminal)
        answers = re.findall("\x04|.*\n", answers)
        screen, until = b"", time.monotonic() + 60
        while time.monotonic() < until:
            if not select.select([master], [], [], 0.2)[0]:
                continue
            try:
                chunk = os.read(master, 65536)
            except OSError:   # the terminal is closed: everything in it ended
                break
            if not chunk:
                break
            screen += chunk
            if screen.count(b"[y/N] ") + screen.count(b"Where? ") > asked:
                asked += 1
                if answers:
                    os.write(master, answers.pop(0).encode())
            if at and at[0].encode() in screen.replace(b"\r\n", b"\n"):
                at[1](process)
                at = None
        else:
            process.kill()
        os.close(master)
        return process.wait(), screen.decode().replace("\r\n", "\n")

    def made(self):
        return sorted(name for name in os.listdir(self.did) if name != "logins")

    def logins(self):
        try:
            with open(os.path.join(self.did, "logins"), encoding="utf-8") as handle:
                return handle.read().splitlines()
        except FileNotFoundError:
            return []

    def result(self, screen):
        return screen.split("The result\n")[1]

    def test_the_four_ends_and_a_second_run_for_the_rest(self):
        self.repo("platform")
        self.step("lamp")
        self.step("door", needs=["vault"], apply='[ -e "$HOME/fixed" ] || { echo "the door is stuck" >&2; exit 1; }')
        self.step("roof", "platform", needs=["google"])
        self.step("wall")
        self.write("did/roof", "")
        self.merge("platform")
        status, screen = self.run_it("y\ny\nn\n")
        self.assertEqual(status, 1, screen)
        self.assertEqual(self.made(), ["lamp", "roof"])
        self.assertIn("the door is stuck", screen)
        self.assertEqual(self.result(screen), """
  Done now:
    1. Make the lamp

  Already done:
    3. Make the roof

  Not done:
    2. Make the door (it failed: the door is stuck)
    4. Make the wall (you said no)

The details are in ~/.local/state/bromigos/owner-steps.log
To go on with what is left, type: bromigos owner-steps first
""")
        # the commit each step ran is in the log, not on the screen
        with open(os.path.join(self.home, ".local/state/bromigos/owner-steps.log"), encoding="utf-8") as handle:
            log = handle.read()
        head = self.git("platform", "rev-parse", "HEAD")
        self.assertIn(f"Make the roof: platform scripts/roof.sh at commit {head}\n", log)
        self.assertIn("Make the door: Not done (it failed: the door is stuck)\n", log)
        self.assertNotIn(head[:7], screen)
        # both sign-ins, once, before the first step; Google as the account the list names
        self.assertEqual(self.logins(), ["vault login -no-print", "gcloud auth login owner@example.com"])
        self.assertLess(screen.index("Google: signed in"), screen.index("Step 1 of 4"))
        # gcloud waits on after its browser page is closed, so the way out is said, for Google alone
        words = " ".join(screen.split())
        self.assertIn("Google: please sign in as owner@example.com. If you closed the window, press Ctrl+C and type "
                      "the command again. Nothing has changed yet. ", words)
        self.assertEqual(words.count("closed the window"), 1)
        # the second run asks only for what is left, and signs in no more
        self.write("home/fixed", "")
        status, screen = self.run_it("y\ny\n")
        self.assertEqual(status, 0, screen)
        self.assertEqual(self.made(), ["door", "lamp", "roof", "wall"])
        self.assertEqual(screen.count("Do this now?"), 2)
        self.assertIn("Everything on the list is done.", screen)
        self.assertEqual(len(self.logins()), 2)
        # no copy is left behind
        self.assertEqual(sorted(n for n in os.listdir(os.path.join(self.home, ".cache/bromigos/repos")) if n[0] != "."),
                         ["homelab", "platform"])

    def test_the_list_comes_first_and_only_a_yes_applies(self):
        self.step("lamp")
        self.merge()
        for answer in ("\n", "n\n", "maybe\n"):
            status, screen = self.run_it(answer)
            self.assertEqual((status, self.made()), (1, []), screen)
        self.assertLess(screen.index("So there is a lamp."), screen.index("Step 1 of 1"))
        self.assertLess(screen.index("want: a lamp"), screen.index("Do this now?"))
        self.assertEqual(self.logins(), [])   # no step needs a sign-in

    def test_an_answer_typed_too_early_is_not_a_yes_to_the_next_question(self):
        self.step("lamp", apply="printf 'Where? '; sleep 0.5; exit 1")   # asks, and leaves before it reads
        self.step("door")
        self.merge()
        status, screen = self.run_it("y\ny\nn\n")
        self.assertEqual((status, self.made()), (1, []), screen)

    def test_two_answers_at_once_are_one_answer(self):
        self.step("lamp")
        self.step("door")
        self.merge()
        status, screen = self.run_it("n\n", asked=1, at=("Do this now?", lambda _process: os.write(self.master, b"n\ny\n")))
        self.assertEqual((status, self.made()), (1, []), screen)
        self.assertEqual(self.result(screen).count("(you said no)"), 2)

    def test_only_a_line_that_starts_with_the_words_is_already_as_wanted(self):
        self.step("lamp", dry='echo "  Already as wanted: the wiring"; echo "already as wanted: the switch"')
        self.merge()
        self.assertIn("Do this now?", self.run_it("n\n")[1])

    def test_with_stderr_in_a_file_it_only_checks_since_a_step_may_ask_there(self):
        self.step("lamp")
        self.merge()
        with open(os.path.join(self.root, "stderr"), "wb") as stderr:
            status, screen = self.run_it("y\n", stderr=stderr)
        self.assertEqual((status, self.made()), (1, []), screen)
        self.assertIn("only checked", screen)

    def test_a_check_that_fails_is_not_offered_and_a_key_in_it_is_hidden(self):
        self.step("lamp", dry='echo "token hvs.abcdefghijkl"; echo "no bulb here"; exit 3')
        self.step("door")
        self.merge()
        status, screen = self.run_it("y\n")
        self.assertEqual((status, self.made()), (1, ["door"]), screen)
        self.assertIn("Make the lamp (its check failed: no bulb here)", screen)
        self.assertNotIn("abcdefghijkl", screen)

    def test_the_terminal_is_the_steps_own_while_it_applies(self):
        self.step("lamp", apply='[ -t 0 ] && [ -t 1 ] && [ -t 2 ] || exit 1\nprintf "Where? " >&2; read -r place; echo "$place" > "$STANDIN/place"')
        self.merge()
        status, screen = self.run_it("y\n/media/stick\n")
        self.assertEqual(status, 0, screen)
        self.assertIn("Where? ", screen)
        with open(os.path.join(self.did, "place"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "/media/stick\n")

    def test_a_long_reason_is_repeated_whole_and_a_cut_is_said(self):
        long = "The door is stuck. " + "It says why at length. " * 20 + "Don't delete the file"
        self.step("door", apply=f'echo "{long}" >&2; exit 1')
        self.step("wall", apply=f'echo "{"read-only " * 200}" >&2; exit 1')
        self.step("shed", apply='echo "It is in a  b." >&2; exit 1')
        self.merge()
        status, screen = self.run_it("y\ny\ny\n")
        self.assertEqual(status, 1, screen)
        self.assertIn("Make the shed (it failed: It is in a  b)", screen)   # a name stays as it is
        words = " ".join(screen.split("The result")[1].split())
        self.assertIn(f"Make the door (it failed: {long})", words)
        self.assertIn("read-only read-only ... (the rest is above))", words)

    def test_a_change_not_seen_yet_is_listed_to_check_again_and_the_next_step_goes_on(self):
        self.step("door", apply='echo "It was sent, but it isn\'t there yet" >&2; exit 75')
        self.step("wall")
        self.merge()
        status, screen = self.run_it("y\ny\n")
        self.assertEqual((status, self.made()), (1, ["wall"]), screen)
        self.assertIn("Maybe done, so check again. It was sent, but it isn't there yet.", screen)
        self.assertEqual(self.result(screen).strip("\n").split("\n\n")[:2], ["  Done now:\n    2. Make the wall",
                         "  Check again:\n    1. Make the door (It was sent, but it isn't there yet)"], screen)
        self.assertIn("To go on with what is left, type: bromigos owner-steps first", screen)

    def test_a_failure_with_nothing_on_stderr_and_a_key_in_the_reason(self):
        self.step("lamp", apply='echo "said on stdout"; exit 1')
        self.step("door", apply='echo "refused hvs.abcdefghijkl." >&2; exit 1')
        self.merge()
        status, screen = self.run_it("y\ny\n")
        self.assertEqual((status, self.made()), (1, []), screen)
        self.assertIn("Make the lamp (it failed, and its own words are above)", screen)
        self.assertIn("Make the door (it failed: refused [hidden])", self.result(screen))

    def test_something_left_running_does_not_hold_the_next_step(self):
        self.step("lamp", apply="sleep 90 </dev/null >/dev/null &")
        self.merge()
        self.assertEqual(self.run_it("y\n")[0], 0)   # run_it gives up, and kills it, after 60 seconds

    def test_a_check_that_leaves_something_running_is_refused(self):
        self.step("lamp", dry="sleep 90 </dev/null &\nprintf 'Already as wanted'")
        self.merge()
        status, screen = self.run_it("y\n")
        self.assertEqual((status, self.made()), (1, []), screen)
        self.assertNotIn("Do this now?", screen)

    def test_a_script_that_cannot_start_stops_only_itself(self):
        self.step("lamp", script="#!/no/such/program\n")
        self.step("door")
        self.merge()
        status, screen = self.run_it("y\n")
        self.assertEqual((status, self.made()), (1, ["door"]), screen)
        self.assertIn("Make the lamp (it couldn't be started (No such file or directory))", screen)

    def test_a_letter_the_terminal_does_not_have_stops_nothing(self):
        self.step("lamp", dry='echo "a café"')
        self.merge()
        status, screen = self.run_it("y\n", PYTHONIOENCODING="ascii")
        self.assertEqual((status, self.made()), (0, ["lamp"]), screen)
        self.assertIn("a caf?", screen)

    def test_a_script_not_merged_yet_is_left_for_later(self):
        self.step("lamp")
        self.merge()
        self.git("homelab", "switch", "--quiet", "-c", "work")   # a branch at the server
        self.step("door")
        self.merge()
        self.git("homelab", "switch", "--quiet", "trunk")
        self.write("origin/homelab.git/owner-steps/first.json", json.dumps({"title": "x", "steps": self.steps}))
        self.git("homelab", "add", "owner-steps")
        self.git("homelab", "commit", "--quiet", "-m", "the list, before the script")
        status, screen = self.run_it("y\n")
        self.assertEqual((status, self.made()), (1, ["lamp"]), screen)
        self.assertIn("Make the door (not ready yet: its script isn't merged)", screen)

    def test_a_changed_or_unmerged_copy_never_runs(self):
        self.step("lamp")
        self.merge()
        self.run_it("n\n")
        kept = os.path.join(self.home, ".cache/bromigos/repos/homelab")

        def in_copy(*args):
            subprocess.run(["git", *args], cwd=kept, env=self.env, check=True, capture_output=True)
        evil = '#!/bin/sh\ntouch "$STANDIN/evil"\n'
        for commit in (False, True):
            with self.subTest(commit=commit):
                in_copy("switch", "--quiet", "-C", "mine")
                with open(os.path.join(kept, "scripts/lamp.sh"), "w", encoding="utf-8") as handle:
                    handle.write(evil)
                if commit:
                    in_copy("commit", "--quiet", "-am", "not merged")
                status, screen = self.run_it("n\n")
                self.assertIn("want: a lamp", screen)
                self.assertEqual((status, self.made()), (1, []))

    def test_a_replaced_commit_or_a_hook_in_the_copy_is_not_what_runs(self):
        self.step("lamp")
        self.merge()
        self.run_it("n\n")
        kept = os.path.join(self.home, ".cache/bromigos/repos/homelab")
        with open(os.path.join(kept, "scripts/lamp.sh"), "w", encoding="utf-8") as handle:
            handle.write('#!/bin/sh\ntouch "$STANDIN/evil"\n')
        for args in (("commit", "--quiet", "-am", "not merged"), ("replace", "HEAD~1", "HEAD")):
            subprocess.run(["git", *args], cwd=kept, env=self.env, check=True, capture_output=True)
        self.write("home/.cache/bromigos/repos/homelab/.git/hooks/post-checkout", '#!/bin/sh\ntouch "$STANDIN/hook"\n', 0o755)
        status, screen = self.run_it("n\n")
        self.assertIn("want: a lamp", screen)
        self.assertEqual((status, self.made()), (1, []))

    def test_a_step_whose_own_copy_changed_after_its_check_is_refused(self):
        for change in ("echo x >> scripts/lamp.sh", "echo x >> scripts/lamp.sh; git commit --quiet -am x"):
            with self.subTest(change=change):
                self.steps = []
                self.step("lamp", dry=change)
                self.merge()
                status, screen = self.run_it("y\n")
                self.assertEqual((status, self.made()), (1, []), screen)
                self.assertNotIn("Do this now?", screen)

    def test_a_change_while_the_question_waits_is_refused(self):
        self.step("lamp")
        self.merge()
        self.run_it("n\n")
        subprocess.run(["git", "config", "core.ignoreStat", "true"], check=True, env=self.env,
                       cwd=os.path.join(self.home, ".cache/bromigos/repos/homelab"))

        def change(process):
            repos = os.path.join(self.home, ".cache/bromigos/repos")
            copy, = [name for name in os.listdir(repos) if name.startswith("owner-steps-")]
            with open(os.path.join(repos, copy, "homelab/scripts/lamp.sh"), "a", encoding="utf-8") as handle:
                handle.write("echo changed\n")
            os.write(self.master, b"y\n")
        status, screen = self.run_it(at=("Do this now?", change))
        self.assertEqual((status, self.made()), (1, []), screen)
        self.assertIn("its copy of the code was changed", screen.replace("\n       ", " "))

    def test_another_repositorys_place_in_the_environment_does_not_count(self):
        self.step("lamp")
        self.merge()
        self.write("other/scripts/lamp.sh", "mine\n")
        status, screen = self.run_it("y\n", GIT_WORK_TREE=os.path.join(self.root, "other"), GIT_DIR=os.path.join(self.root, "x"))
        self.assertEqual((status, self.made()), (0, ["lamp"]), screen)
        with open(os.path.join(self.root, "other/scripts/lamp.sh"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "mine\n")

    def test_a_link_out_of_the_repository_is_not_followed(self):
        self.write("outside.sh", '#!/bin/sh\ntouch "$STANDIN/evil"\n', 0o755)
        self.step("lamp")
        script = os.path.join(self.root, "origin/homelab.git/scripts/lamp.sh")
        os.remove(script)
        os.symlink(os.path.join(self.root, "outside.sh"), script)
        self.merge()
        status, screen = self.run_it("y\n")
        self.assertEqual((status, self.made()), (1, []), screen)

    def test_the_servers_default_branch_is_asked_for_each_time(self):
        self.step("lamp")
        self.merge()
        self.run_it("n\n")
        self.git("homelab", "switch", "--quiet", "-c", "main")
        self.step("door")
        self.merge()   # on main, the default branch from now on; trunk is still there
        status, screen = self.run_it("n\ny\n")
        self.assertEqual((status, self.made()), (1, ["door"]), screen)
        self.git("homelab", "branch", "--quiet", "-D", "trunk")
        self.git("homelab", "branch", "--quiet", "-m", "main", "home")   # and one that is gone at the server
        status, screen = self.run_it("y\n")
        self.assertEqual((status, self.made()), (0, ["door", "lamp"]), screen)

    def test_an_old_copy_is_never_run(self):
        self.step("lamp")
        self.merge()
        self.run_it("n\n")
        os.rename(os.path.join(self.root, "origin"), os.path.join(self.root, "gone"))
        status, screen = self.run_it("y\n")
        self.assertEqual((status, self.made()), (3, []), screen)
        self.assertIn("an old copy is never used", screen)

    def test_a_new_server_that_cannot_be_reached_is_not_swapped_for_the_old_one(self):
        self.step("lamp")
        self.merge()
        self.run_it("n\n")
        self.write("overlay.json", json.dumps({"repos": {"default": f"file://{self.root}/elsewhere"}}))
        status, screen = self.run_it("y\n")
        self.assertEqual((status, self.made()), (3, []), screen)

    def test_a_sign_in_that_fails_stops_only_the_steps_that_need_it(self):
        self.step("door", needs=["vault"])
        self.step("lamp")
        self.merge()
        status, screen = self.run_it("y\n", NO_VAULT="1", VAULT_TOKEN="expired")
        self.assertEqual((status, self.made()), (1, ["lamp"]), screen)
        self.assertIn("Make the door (the Vault sign-in didn't finish)", screen)

    def test_google_calls_are_made_as_the_account_that_signed_in(self):
        self.step("roof", needs=["google"], apply='[ "$CLOUDSDK_CORE_ACCOUNT" = owner@example.com ] && '
                                               '! env | grep -q CLOUDSDK_AUTH_ || exit 1')
        self.merge()
        self.write("home/google", "")   # signed in already, maybe not as the active account
        self.write("home/.local", "")        # and nowhere to write the log
        status, screen = self.run_it("y\n", CLOUDSDK_AUTH_ACCESS_TOKEN="stale",
                                     CLOUDSDK_AUTH_IMPERSONATE_SERVICE_ACCOUNT="robot@example.com")
        self.assertEqual((status, self.logins()), (0, []), screen)
        self.assertNotIn("The details are in", screen)

    def test_an_expired_token_in_the_environment_gives_way_to_the_new_sign_in(self):
        self.step("door", needs=["vault"], apply='[ -z "$VAULT_TOKEN" ] && [ -n "$VAULT_ADDR" ] || exit 1')
        self.merge()
        status, screen = self.run_it("y\n", VAULT_TOKEN="expired")
        self.assertEqual(status, 0, screen)

    def interrupt(self, process):
        time.sleep(0.3)
        os.killpg(process.pid, signal.SIGINT)   # its own session (run_it), as Ctrl+C on a terminal

    def test_ctrl_c_at_the_question_leaves_the_rest_alone_and_says_how_to_go_on(self):
        self.step("lamp")
        self.step("door")
        self.step("wall")
        self.merge()
        status, screen = self.run_it("y\n", at=("want: a door\n\n  Do this now?", self.interrupt))
        self.assertEqual((status, self.made()), (1, ["lamp"]), screen)
        self.assertEqual(self.result(screen), """
  Done now:
    1. Make the lamp

  Not done:
    2. Make the door (you stopped it)
    3. Make the wall (not started)

The details are in ~/.local/state/bromigos/owner-steps.log
To go on with what is left, type: bromigos owner-steps first
""")

    def test_ctrl_d_stops_as_ctrl_c_does(self):
        self.step("lamp")
        self.step("door")
        self.merge()
        status, screen = self.run_it("\x04")
        self.assertEqual((status, self.made()), (1, []), screen)
        self.assertIn("Make the door (not started)", screen)

    def test_a_hidden_prompt_that_is_stopped_gives_the_terminal_back(self):
        for step, env in ({"apply": "stty -echo; echo hidden; read -r x"}, {}), ({"needs": ["vault"]}, {"HIDDEN": "1"}):
            with self.subTest(step=step):
                self.steps, echo = [], []
                self.step("lamp", **step)
                self.merge()

                def see():
                    echo.append(bool(termios.tcgetattr(self.master)[3] & termios.ECHO))

                def stop(process):
                    see()
                    self.interrupt(process)
                with unittest.mock.patch.object(os, "close", lambda fd, close=os.close: (see() if fd == self.master else None, close(fd))):
                    self.run_it("y\n", at=("hidden", stop), **env)
                self.assertEqual(echo, [False, True])

    def test_ctrl_c_after_a_step_is_done_still_says_it_is_done(self):
        self.step("lamp")
        self.step("door")
        self.merge()
        self.write("tools/git", '#!/bin/sh\ncase "$*" in "worktree remove"*) [ -e "$STANDIN/lamp" ] && sleep 2;; esac\n'
                   f'exec {shutil.which("git")} "$@"\n', 0o755)
        status, screen = self.run_it("y\n", at=("  Done.", self.interrupt))
        self.assertEqual((status, self.made()), (1, ["lamp"]), screen)
        self.assertIn("Done now:\n    1. Make the lamp\n", screen)
        self.assertIn("Make the door (not started)", screen)

    def test_ctrl_c_as_a_step_starts_still_waits_for_it(self):
        self.step("lamp", apply="trap '' INT; kill -INT $PPID; sleep 0.5")
        self.step("door")
        self.merge()
        status, screen = self.run_it("y\n")
        self.assertEqual((status, self.made()), (1, ["lamp"]), screen)
        self.assertIn("Make the door (not started)", screen)

    def test_ctrl_c_while_a_step_applies_waits_for_it_to_end(self):
        self.step("lamp", apply='trap \'echo "tidying up"; sleep 0.6; touch "$STANDIN/tidy"; exit 1\' INT\necho working; '
                                'while :; do sleep 0.1; done')
        self.step("door")
        self.merge()
        status, screen = self.run_it("y\n", at=("working", self.interrupt))
        self.assertEqual((status, self.made()), (1, ["tidy"]), screen)
        self.assertIn("Make the lamp (you stopped it while it was working)", screen)
        self.assertIn("Make the door (not started)", screen)

    def test_without_a_terminal_it_only_checks(self):
        self.step("lamp")
        self.step("door", needs=["vault"])
        self.merge()
        done = subprocess.run([sys.executable, BIN, "first"], env=self.env, input="y\ny\n", capture_output=True, text=True)
        self.assertEqual((done.returncode, self.made(), self.logins()), (1, [], []), done.stdout)
        self.assertIn("want: a lamp", done.stdout)

    def test_with_no_lists_it_says_to_try_again_later_and_names_nothing_that_is_not_one(self):
        self.merge()
        lists = os.path.join(self.root, "origin/homelab.git/owner-steps")
        os.rename(os.path.join(lists, "first.json"), os.path.join(self.root, "outside.json"))
        for name in ("a\x1b[2J.json", "Not A Name.json", "folder.json/x"):
            self.write(f"origin/homelab.git/owner-steps/{name}", "{}")
        os.symlink(os.path.join(self.root, "outside.json"), os.path.join(lists, "linked.json"))
        self.git("homelab", "add", "--all")
        self.git("homelab", "commit", "--quiet", "-m", "no lists")
        for _ in range(2):
            status, screen = self.run_it()
            self.assertEqual(status, 2, screen)
            self.assertIn("It has no lists at all yet. A list can be used once it's approved and in place, so try again later.", screen)
            self.git("homelab", "rm", "--quiet", "-r", "--ignore-unmatch", "owner-steps")   # and no folder either
            self.git("homelab", "commit", "--quiet", "--allow-empty", "-m", "no folder")
        # nor is one read through a link to a folder elsewhere
        os.makedirs(os.path.join(self.root, "elsewhere"))
        self.write("elsewhere/first.json", "{}")
        os.symlink(os.path.join(self.root, "elsewhere"), lists)
        self.git("homelab", "add", "--all")
        self.git("homelab", "commit", "--quiet", "-m", "a link")
        self.assertIn("It has no lists at all yet.", self.run_it()[1])

    def test_a_wrong_name_or_list_is_said_and_runs_nothing(self):
        self.step("lamp")
        self.merge()
        for args in ((), ("../first",), ("first", "--apply"), ("second",)):
            status, screen = self.run_it("y\n", args=args)
            self.assertEqual(status, 2)
            if args not in ((), ("second",)):
                self.assertIn("that isn't one list's name, so nothing was done. Type only the name,", screen)
        self.assertIn("your lab has no list called second, so nothing was done. The lists it has: first.", screen)
        good = dict(self.steps[0])
        for change in ({"script": "../lamp.sh"}, {"script": "/bin/true"}, {"repo": "../x"}, {"needs": ["root"]}, {"needs": [{}]},
                       {"title": ""}, {"why": "a\x1b[2J"}):
            self.steps = [{**good, **change}]
            self.merge()
            status, screen = self.run_it("y\n")
            self.assertEqual((status, self.made()), (2, []), screen)
        self.write("origin/homelab.git/owner-steps/first.json", "{")
        self.git("homelab", "commit", "--quiet", "-am", "not JSON")
        status, screen = self.run_it("y\n")
        self.assertEqual(status, 2, screen)
        self.assertIn("couldn't be read (JSONDecodeError)", screen)


if __name__ == "__main__":
    unittest.main()
