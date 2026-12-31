"""`bromigos lead` (bin/bromigos-lead): the session that stays, and messages into it that are never yours.

A stand-in tmux and ghost on PATH that write down what they were asked, and a HOME of the test's own.

    python -m unittest discover -s tests/ghost-setup -p test_lead.py
"""
import json
import os
import pty
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "lib"))

import bromigos_ghost_coordinator as C  # noqa: E402

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "bin", "bromigos-lead")
TMUX = """#!/usr/bin/env python3
import json, os, sys
T = os.environ["STAND"]; args = sys.argv[1:]; up = os.path.join(T, "up")
with open(os.path.join(T, "log"), "a") as f: f.write(json.dumps(["tmux", *args]) + "\\n")
if args[0] == "has-session": sys.exit(0 if os.path.exists(up) else 1)
if args[0] == "new-session":
    if os.path.exists(os.path.join(T, "broken")): sys.exit("no server")
    open(up, "w").close()
if args[0] == "show-options": print(os.environ.get("PREFIX", "C-b"))
"""
# It answers from the third call after its start on, as a ghost that is still loading does.
GHOST = """#!/usr/bin/env python3
import json, os, sys
T = os.environ["STAND"]
if sys.argv[1] == "--version": print("ghost " + os.environ.get("GHOST_IS", "0.1.32") + " (OpenCode 2.4.5 pinned)"); sys.exit()
if sys.argv[1] == "pane":
    with open(os.path.join(T, "log"), "a") as f: f.write(json.dumps(["ghost", *sys.argv[1:]]) + "\\n")
    sys.exit()
method, params = sys.argv[2], json.loads(sys.argv[3])
with open(os.path.join(T, "log"), "a") as f: f.write(json.dumps(["ghost", method, params]) + "\\n")
if not os.path.exists(os.path.join(T, "up")): sys.exit("ghost: no ghost is running")
n = os.path.join(T, "asked"); asked = int(open(n).read()) + 1 if os.path.exists(n) else 1
with open(n, "w") as f: f.write(str(asked))
if asked < 3: sys.exit("ghost: no ghost is running")
if method == "hello": print(json.dumps({"ok": True, "result": {"ghost": "1", **({} if os.path.exists(os.path.join(T, "old")) else {"by": True, "first": True, "sender": True} if os.path.exists(os.path.join(T, "first")) else {"by": True})}})); sys.exit()
refuse = os.path.join(T, "refuse")
if os.path.exists(refuse): print(json.dumps({"ok": False, "error": json.load(open(refuse))})); sys.exit(1)
print(json.dumps({"ok": True, "result": {"steer": "st_1"}}))
"""


class Lead(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = os.path.realpath(tmp.name)
        self.home = os.path.join(self.t, "home")
        os.makedirs(os.path.join(self.home, ".config/ghost-shift"))
        self.work = os.path.join(self.t, "work")
        os.mkdir(self.work)
        self.bin = os.path.join(self.t, "bin")
        os.mkdir(self.bin)
        for name, text in (("tmux", TMUX), ("ghost", GHOST)):
            path = os.path.join(self.bin, name)
            with open(path, "w") as f:
                f.write(text)
            os.chmod(path, 0o755)

        self.log = os.path.join(self.home, ".local/state/ghost-shift/sessions/ses_lead.jsonl")
        os.makedirs(os.path.dirname(self.log))
        with open(self.log, "w"):
            pass

    def mark(self, name, text=""):
        with open(os.path.join(self.t, name), "w") as f:
            f.write(text)

    def env(self, **more):
        return {"PATH": f"{self.bin}:{os.path.dirname(sys.executable)}:/usr/bin:/bin", "HOME": self.home, "STAND": self.t, "BROMIGOS_LEAD_WAIT": "6", **more}

    def run_lead(self, *args, screen=False, said="", **env):
        """The command's end; `screen`: in a terminal."""
        call = [sys.executable, SCRIPT, *args]
        if not screen:
            return subprocess.run(call, env=self.env(**env), input=said, capture_output=True, text=True, timeout=60)
        ours, theirs = pty.openpty()
        try:
            return subprocess.run(call, env=self.env(**env), stdin=theirs, capture_output=True, text=True, timeout=60)
        finally:
            os.close(ours)
            os.close(theirs)

    def asked(self, who, what=None):
        try:
            with open(os.path.join(self.t, "log")) as f:
                rows = [json.loads(line) for line in f]
        except FileNotFoundError:
            return []
        return [row[1:] for row in rows if row[0] == who and what in (None, row[1])]

    def test_the_first_time_it_is_made_and_after_that_come_back_to(self):
        with open(os.path.join(self.home, ".config/ghost-shift/coordinator.json"), "w") as f:
            json.dump({"folder": self.work}, f)
        self.assertEqual(self.run_lead(screen=True, PREFIX="C-a").returncode, 0)
        self.assertEqual(self.asked("tmux", "new-session"), [["new-session", "-d", "-s", "lead", "-c", self.work, "ghost", self.work, "--session", "ses_lead"]])
        self.assertIn("leave: Ctrl-a, then d", json.dumps(self.asked("tmux", "set-option")))
        self.assertEqual(self.run_lead(screen=True).returncode, 0)
        self.assertEqual(len(self.asked("tmux", "new-session")), 1)
        self.assertEqual(self.asked("tmux", "attach-session"), [["attach-session", "-t", "=lead"]] * 2)
        self.assertEqual(self.run_lead(screen=True, TMUX="/tmp/x,1,0").returncode, 0)
        self.assertEqual(self.asked("tmux", "switch-client"), [["switch-client", "-t", "=lead"]], "inside tmux")

    def test_in_herdr_ghost_shows_it_in_the_list_while_it_is_open_here(self):
        pane = ["pane", "--session", "ses_lead", "--label", "VECTOR · Lead", "--", "tmux", "attach-session", "-t", "=lead"]
        self.assertEqual(self.run_lead(screen=True, HERDR_ENV="1", GHOST_IS="0.1.33").returncode, 0)
        self.assertEqual((self.asked("ghost", "pane"), self.asked("tmux", "attach-session")), ([pane], []))
        # Without Herdr, inside tmux, and with a ghost that can't: as ever.
        for env in ({"GHOST_IS": "0.1.33"}, {"HERDR_ENV": "1", "GHOST_IS": "0.1.33", "TMUX": "/tmp/x,1,0"}, {"HERDR_ENV": "1"}, {"HERDR_ENV": "1", "GHOST_IS": "unknown"}):
            self.assertEqual(self.run_lead(screen=True, **env).returncode, 0)
        self.assertEqual(len(self.asked("ghost", "pane")), 1)
        self.assertEqual(len(self.asked("tmux", "attach-session")), 3)

    def rules(self, text, **kept):
        """The Lead's rules file as an earlier version left it, or as the person did. Answers what reads it and the kept settings."""
        d = os.path.join(self.home, ".config/ghost-shift")
        with open(os.path.join(d, "coordinator.json"), "w") as f:
            json.dump({"folder": self.work, "company": "example-co", "seat": "vector", "wrapper": "/opt/push.sh", **kept}, f)
        with open(os.path.join(d, "coordinator-rules.md"), "w") as f:
            f.write(text)

        def look():
            with open(os.path.join(d, "coordinator-rules.md")) as r, open(os.path.join(d, "coordinator.json")) as k:
                return r.read(), json.load(k)
        return look

    def before(self):
        """What bromigos-core wrote before it kept a mark, with this test's folder."""
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "coordinator-rules-2026-12-27.md")) as f:
            return f.read().replace("~/org", self.work)

    def test_after_an_update_the_leads_rules_are_new_without_a_command(self):
        look = self.rules(self.before())
        r = self.run_lead(screen=True)
        self.assertEqual((r.returncode, r.stderr), (0, ""), "nothing the person has to know")
        text, kept = look()
        self.assertIn("a full fleet is no reason", text)
        self.assertNotIn("files no ghost may change", text)
        self.assertIn("/opt/push.sh git commit", text)
        self.assertIn(f"for example-co from {self.work}", text)
        self.assertEqual((kept["company"], kept["seat"]), ("example-co", "vector"), "what the setup keeps stays")
        # From now on the kept mark says the file is what this program wrote, whatever its rules were.
        older = text.replace("## Builders", "## The builders")
        mark = C.rules_mark(older, {"company": "example-co", "folder": self.work, "wrapper": "/opt/push.sh"})
        look = self.rules(older, rules_mark=mark)
        self.assertEqual(self.run_lead("tell", "hello").returncode, 0)
        self.assertEqual(look()[0], text, "a script's message renews them too")

    def test_it_starts_vectors_tools_for_the_folders_company_after_an_update(self):
        self.rules(self.before())
        path = os.path.join(self.home, ".config/ghost-shift/ghost.json")
        written, environ = ["/x/bromigos-mcp", "serve", "--seat", "vector"], {"XDG_CONFIG_HOME": os.path.join(self.home, ".config"), "BROMIGOS_MCP": "/x/bromigos-mcp"}
        # Only what the setup wrote is renewed: another program with the same words after it, or another kind of server, is the person's.
        for kind, command, after in (("local", written, [*written, "--folder-company"]), ("local", ["/x/mine", "--all"], ["/x/mine", "--all"]),
                                     ("local", ["/x/mine", *written[1:]], ["/x/mine", *written[1:]]), ("remote", written, written)):
            with open(path, "w") as f:
                json.dump({"theme": "x", "mcp": {"servers": {"bromigos": {"type": kind, "command": command}, "other": {"url": "y"}}}}, f)
            self.assertTrue(C.renew_tools(environ) is (command != after))
            with open(path) as f:
                got = json.load(f)
            self.assertEqual((got["theme"], got["mcp"]["servers"]["bromigos"]["command"], got["mcp"]["servers"]["other"]), ("x", after, {"url": "y"}))
            self.assertFalse(C.renew_tools(environ), "nothing to write the second time")

    def test_the_tools_are_held_to_their_company_whatever_else_fails(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("bromigos_lead", SCRIPT)
        lead = importlib.util.module_from_spec(importlib.util.spec_from_loader("bromigos_lead", loader))
        loader.exec_module(lead)
        def broken(*_):
            raise C.Stop("no such remote")
        for repositories, tools, done, words in ((broken, lambda: None, ["tools"], "where ghost reads the repositories from"),
                                                 (lambda _priv: None, broken, ["repositories"], "may still reach every company")):
            ran, said = [], []
            with unittest.mock.patch.object(C, "renew_repositories", lambda priv: (repositories(priv), ran.append("repositories"))), \
                    unittest.mock.patch.object(C, "renew_tools", lambda: (tools(), ran.append("tools"))):
                lead.renew_repositories(said.append)
            self.assertEqual((ran, len(said)), (done, 1))
            self.assertIn(words, said[0])

    def test_rules_the_person_changed_stay_theirs_and_are_said_once(self):
        mine = self.before() + "\nAlways answer in one line.\n"
        look = self.rules(mine)
        self.assertNotIn("changed", self.run_lead("tell", "hello").stderr, "a script's reader isn't the person")
        first, second = self.run_lead(screen=True, BROMIGOS_LEAD_READ="0"), self.run_lead(screen=True, BROMIGOS_LEAD_READ="0")
        self.assertEqual(look()[0], mine)
        self.assertEqual(len(first.stderr.splitlines()), 1, first.stderr)
        self.assertIn("You changed", first.stderr)
        self.assertIn("bromigos ghost setup coordinator", first.stderr)
        self.assertEqual(second.stderr, "")

    def test_where_nothing_was_set_up_no_rules_appear_and_a_broken_file_never_keeps_it_shut(self):
        d = os.path.join(self.home, ".config/ghost-shift")
        self.assertEqual(self.run_lead(screen=True).stderr, "")
        self.assertEqual(os.listdir(d), [])
        with open(os.path.join(d, "coordinator.json"), "w") as f:
            f.write("{")
        r = self.run_lead(screen=True, BROMIGOS_LEAD_READ="0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("couldn't be brought up to date", r.stderr)
        self.assertEqual(len(self.asked("tmux", "attach-session")), 2)

    def test_its_folder(self):
        self.run_lead(screen=True)
        self.assertEqual(self.asked("tmux", "new-session")[0][6:8], ["ghost", self.home], "nothing set up: the home folder")
        os.remove(os.path.join(self.t, "up"))
        self.run_lead("--folder", self.work, screen=True)
        self.assertEqual(self.asked("tmux", "new-session")[1][6:8], ["ghost", self.work])
        gone = self.run_lead("--folder", "/no/such", screen=True)
        self.assertEqual((gone.returncode, "is no folder" in gone.stderr), (1, True))

    def test_without_a_terminal_it_opens_nothing(self):
        r = self.run_lead()
        self.assertEqual(r.returncode, 1)
        self.assertIn("run it in a terminal", r.stderr)
        self.assertEqual(self.asked("tmux"), [])

    def test_a_message_names_its_program_and_starts_the_session_when_there_is_none(self):
        r = self.run_lead("tell", "--from", "night-script", "it", "failed")
        self.assertEqual((r.returncode, r.stdout), (0, "Sent. Read it: bromigos lead\n"), r.stderr)
        self.assertEqual(len(self.asked("tmux", "new-session")), 1)
        self.assertEqual(self.asked("ghost", "steer"), [["steer", {"session": "ses_lead", "kind": "message", "by": "night-script", "text": "it failed"}]])
        self.assertEqual(self.asked("tmux", "attach-session"), [])
        r = self.run_lead("tell", said="two\nlines\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        last = self.asked("ghost", "steer")[-1][1]
        self.assertEqual((last["by"], last["text"]), ("another program", "two\nlines\n"), "never without a name")
        self.assertEqual(len(self.asked("tmux", "new-session")), 1)

    def test_the_first_message_can_be_a_programs(self):
        os.remove(self.log)
        self.mark("first")
        r = self.run_lead("tell", "--from", "handoff", "read it")
        self.assertEqual((r.returncode, r.stdout), (0, "Sent. Read it: bromigos lead\n"), r.stderr)
        self.assertEqual(self.asked("ghost", "steer"), [["steer", {"session": "ses_lead", "kind": "message", "by": "handoff", "text": "read it"}]])
        self.assertEqual(len(self.asked("tmux", "new-session")), 1, "opened for it, without a window")

    def test_a_coding_session_is_named_as_one(self):
        self.mark("first")
        for args, env, want in (((), {"CLAUDECODE": "1"}, ("Claude Code", "session")), ((), {"CODEX_THREAD_ID": "t"}, ("Codex", "session")),
                                (("--from", "Claude Code session"), {}, ("Claude Code session", "session")),
                                (("--from", "night-script"), {"CLAUDECODE": "1"}, ("night-script", None))):
            r = self.run_lead("tell", *args, "x", **env)
            self.assertEqual(r.returncode, 0, r.stderr)
            last = self.asked("ghost", "steer")[-1][1]
            self.assertEqual((last["by"], last.get("sender")), want)

    def test_a_ghost_that_cant_begin_with_one_says_so(self):
        os.remove(self.log)
        r = self.run_lead("tell", "x")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no conversation yet", r.stderr)
        self.assertIn("update ghost", r.stderr)
        self.assertEqual(self.asked("ghost", "steer"), [])

    def test_a_ghost_that_would_take_it_for_yours_gets_nothing(self):
        self.mark("old")
        r = self.run_lead("tell", "start a builder")
        self.assertEqual(r.returncode, 1)
        self.assertIn("nothing was sent", r.stderr)
        self.assertEqual(self.asked("ghost", "steer"), [])

    def test_what_ghost_refuses_is_said_and_not_sent_again(self):
        self.mark("refuse", json.dumps({"code": "bad_request", "message": "by names the program"}))
        r = self.run_lead("tell", "--from", "a\nb", "x")
        self.assertEqual((r.returncode, r.stderr.splitlines()[-1]), (1, "bromigos lead: by names the program"))
        self.assertEqual(len(self.asked("ghost", "steer")), 1)

    def test_a_session_that_never_answers_and_one_that_cant_start(self):
        self.mark("refuse", json.dumps({"code": "not_found", "message": "no running ghost has it"}))
        r = self.run_lead("tell", "x", BROMIGOS_LEAD_WAIT="2")
        self.assertEqual(r.returncode, 1)
        self.assertIn("nothing was sent", r.stderr)
        os.remove(os.path.join(self.t, "up"))
        self.mark("broken")
        r = self.run_lead("tell", "x")
        self.assertEqual((r.returncode, "tmux couldn't start it: no server" in r.stderr), (1, True))

    def test_wrong_calls_do_nothing(self):
        for args, said in ((["tell"], ""), (["tell", "  "], ""), (["tell", "-", "--folder", "x"], ""), (["--from", "x"], ""), (["tell", "x" * 60_001], "")):
            r = self.run_lead(*args, said=said)
            self.assertEqual(r.returncode, 1, args[:3])
        self.assertEqual(self.asked("ghost", "steer"), [])
        self.assertEqual(self.run_lead("--help").returncode, 0)


if __name__ == "__main__":
    unittest.main()
