"""The shift's notices on the desktop (bromigos_shiftnotices, `bromigos shift notices` and
`bromigos shift notify`): one banner per collapse key, replaced in place and withdrawn on a
retract; cards and held notices; the lock screen's fixed words; presence from logind's hints.
Stand-ins for the store, the notification daemon and logind: nothing is shown on a screen.

    cd desktop && PYTHONPATH=lib python -m unittest discover -s tests -p 'test_shift_notices.py'
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
ROOT = os.path.dirname(DESKTOP)
sys.path.insert(0, os.path.join(DESKTOP, "lib"))
FIXTURE = os.path.join(ROOT, "homelab", "tests", "fixtures", "shift", "example-co.json")
BIN = os.path.join(DESKTOP, "bin", "bromigos-shift")

import bromigos_shiftdesk as D  # noqa: E402

if D.S is not None:
    import bromigos_shiftnotices as N

KEY = "example-co/ses_aaaaaaaaaaaaaaaaaaaaaaaaaa/req_qqqqqqqqqqqqqqqqqqqqqqqq41"


def notice(seq, action="show", deliver="banner", key=KEY, **kw):
    return dict({"notice_seq": seq, "tenant": "example-co", "collapse_key": key, "action": action,
                 "priority": "request", "deliver": deliver, "because": "Q-41 needs you: the From address",
                 "open": "/c/example-co/s/ses_aaaaaaaaaaaaaaaaaaaaaaaaaa/request/Q-41",
                 "lock_text": "A shift needs you"}, **kw)


class Store:
    def __init__(self):
        self.queue, self.backlog, self.presences = [], [], []

    def notices(self, after=0, wait=None):
        if wait is None:
            rows = [n for n in self.backlog if n["notice_seq"] > after]
        else:
            rows, self.queue = [n for n in self.queue if n["notice_seq"] > after], []
        return rows, max([after] + [n["notice_seq"] for n in rows])

    def presence(self, surface, active=True):
        self.presences.append((surface, active))


class Daemon:
    def __init__(self):
        self.shown, self.closed, self.next = [], [], 100

    def show(self, key, summary, body, urgency, replace_id=None, route=None, app="Shift", icon=None):
        self.shown.append({"key": key, "summary": summary, "body": body, "urgency": urgency, "replace": replace_id,
                           "route": route, "app": app, "icon": icon})
        if replace_id:
            return replace_id
        self.next += 1
        return self.next

    def close(self, key, nid):
        self.closed.append((key, nid))


class Session:
    def __init__(self):
        self.h = {"idle": False, "locked": False}

    def hints(self):
        return dict(self.h)


@unittest.skipIf(D.S is None, "the shift's reader (homelab/lib) isn't in this checkout")
class FollowerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": self.tmp})
        self.env.start()
        self.store, self.daemon, self.session = Store(), Daemon(), Session()
        self.now = [1000.0]
        self.bars = []
        self.f = self.follower()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def follower(self):
        return N.Follower(self.store, self.daemon, self.session, path=os.path.join(self.tmp, "state.json"),
                          clock=lambda: self.now[0], bar=lambda: self.bars.append(1))

    def started(self):
        self.store.backlog = [notice(1), notice(2, key="example-co/ses_old")]
        self.f.once()                              # a new follower starts at the newest: nothing from before
        self.assertEqual(self.daemon.shown, [])
        self.assertEqual(self.f.state["after"], 2)

    def test_show_update_retract_by_collapse_key(self):
        self.started()
        self.store.queue = [notice(3)]
        self.f.once()
        first = self.daemon.shown[-1]
        self.assertEqual((first["summary"], first["urgency"], first["replace"]), ("Your shift needs you", "critical", None))   # no ghost named: never "a ghost"
        self.assertEqual(first["body"], "Q-41 needs you: the From address")
        self.assertTrue(first["route"].endswith("/request/Q-41"))
        self.store.queue = [notice(4, action="update", because="Q-41 needs you: revised")]
        self.f.once()
        self.assertEqual(self.daemon.shown[-1]["replace"], 101, "an update replaces the banner in place")
        self.assertEqual(len({s["key"] for s in self.daemon.shown}), 1)
        self.store.queue = [notice(5, action="retract")]
        self.f.once()
        self.assertEqual(self.daemon.closed, [(KEY, 101)], "an answered request's banner is withdrawn")
        self.assertNotIn(KEY, self.f.state["ids"])

    def test_the_question_is_the_title_and_the_face_the_icon(self):
        """With a store that has the request: its question as the title, the ghost who asked as
        a round face and in the header; locked, none of it."""
        self.store.request = lambda tenant, short: {"short_id": short, "question": "Send it from support?",
                                                    "requester": {"kind": "ghost", "id": "security"}}
        self.started()
        self.store.queue = [notice(3)]
        self.f.once()
        b = self.daemon.shown[-1]
        self.assertEqual(b["summary"], "Send it from support?")
        self.assertEqual(b["body"], "Q-41 needs you: the From address")
        self.assertEqual(b["app"], "Shift · example-co · Security · Kai")
        self.assertTrue(b["icon"].endswith("/art/ghosts/faces/security-128.webp"), b["icon"])   # the ghost who asks, as its portrait
        self.session.h["locked"] = True
        self.store.queue = [notice(4, action="update")]
        self.f.once()
        b = self.daemon.shown[-1]
        self.assertEqual((b["summary"], b["app"], b["icon"]), ("A shift needs you", "Shift", None))

    def test_a_request_without_a_question_names_its_ghost(self):
        self.store.request = lambda tenant, short: {"question": "", "requester": {"kind": "ghost", "id": "builder"}}
        self.started()
        self.store.queue = [notice(3)]
        self.f.once()
        b = self.daemon.shown[-1]
        self.assertEqual((b["summary"], b["app"]), ("Builder · Max needs you", "Shift · example-co · Builder · Max"))

    def test_an_old_post_names_the_new_ghost(self):
        # a request from before the cast: asked by "fandroid", its words "@FANDROID …" and "@Governor Voss …"
        self.store.request = lambda tenant, short: {"question": "@FANDROID I narrowed agents#1286 to the parser fix.",
                                                    "requester": {"kind": "ghost", "id": "fandroid"}}
        self.started()
        self.store.queue = [notice(3, because="@Governor Voss approved agents#1136, low risk.")]
        self.f.once()
        b = self.daemon.shown[-1]
        self.assertEqual((b["summary"], b["app"]), ("@Builder · Max I narrowed agents#1286 to the parser fix.", "Shift · example-co · Builder · Max"))
        shown = json.dumps(b, ensure_ascii=False)
        for old in ("FANDROID", "fandroid", "Governor Voss", "Voss"):
            self.assertNotIn(old, shown)

    def test_a_ghost_outside_the_roster_has_no_face(self):
        self.store.request = lambda tenant, short: {"question": "Q?", "requester": {"kind": "ghost", "id": "unlisted"}}
        self.started()
        self.store.queue = [notice(3)]
        self.f.once()
        b = self.daemon.shown[-1]
        self.assertEqual((b["app"], b["icon"]), ("Shift · example-co", None))

    def test_a_card_makes_no_banner(self):
        self.started()
        self.store.queue = [notice(3, deliver="card")]
        self.f.once()
        self.assertEqual(self.daemon.shown, [])
        self.assertTrue(self.bars, "the bar reads again")

    def test_held_until_quiet_hours_end(self):
        self.started()
        self.store.queue = [notice(3, deliver="held", hold_until="1970-01-01T00:30:00Z")]   # 1800 s
        self.f.once()
        self.assertEqual(self.daemon.shown, [])
        self.now[0] = 1801
        self.f.tick()
        self.assertEqual(len(self.daemon.shown), 1)

    def test_a_retract_drops_what_was_held(self):
        self.started()
        self.store.queue = [notice(3, deliver="held", hold_until="1970-01-01T00:30:00Z"), notice(4, action="retract")]
        self.f.once()
        self.now[0] = 1801
        self.f.tick()
        self.assertEqual(self.daemon.shown, [])

    def test_locked_shows_the_fixed_words_then_the_because_line(self):
        self.started()
        self.session.h["locked"] = True
        self.store.queue = [notice(3)]
        self.f.once()
        self.assertEqual((self.daemon.shown[-1]["summary"], self.daemon.shown[-1]["body"]), ("A shift needs you", ""))
        self.session.h["locked"] = False
        self.f.tick()
        last = self.daemon.shown[-1]
        self.assertEqual(last["body"], "Q-41 needs you: the From address")
        self.assertEqual(last["replace"], 101)
        self.assertEqual(self.f.state["locked"], {})

    def test_presence_only_while_here(self):
        self.f.tick()
        self.assertEqual(self.store.presences, [("desktop", True)])
        self.f.tick()
        self.assertEqual(len(self.store.presences), 1, "once a minute, not every read")
        self.now[0] += 61
        self.session.h["idle"] = True
        self.f.tick()
        self.assertEqual(len(self.store.presences), 1, "idle: the phone may tell you")
        self.session.h = {"idle": False, "locked": False}
        self.f.tick()
        self.assertEqual(len(self.store.presences), 2)
        self.assertTrue(N.running())                # the heartbeat the bar checks

    def test_a_restart_neither_repeats_nor_loses(self):
        self.started()
        self.store.queue = [notice(3)]
        self.f.once()
        again = self.follower()
        self.assertEqual(again.state["after"], 3)
        self.assertEqual(again.state["ids"], {KEY: 101})


@unittest.skipIf(D.S is None, "the shift's reader isn't in this checkout")
class NotifySendTest(unittest.TestCase):
    def test_argv_and_close(self):
        calls = []

        class P:
            def __init__(self, argv, **kw):
                calls.append(argv)
                self.stdout = iter(["42\n"])
                self.stdout = type("O", (), {"readline": lambda s: "42\n", "__iter__": lambda s: iter([])})()

            def poll(self):
                return 0

            def wait(self, timeout=None):
                return 0
        with mock.patch.object(N.subprocess, "Popen", P), mock.patch.object(N.subprocess, "run") as run:
            ns = N.NotifySend(opener=lambda **k: None)
            self.assertEqual(ns.show(KEY, "Builder · Max needs you", "Q-41 needs you", "critical"), 42)
            self.assertEqual(ns.show(KEY, "Builder · Max needs you", "again", "critical", replace_id=42,
                                     route="/c/example-co/s/x"), 42)
            ns.close(KEY, 42)
        self.assertIn("--print-id", calls[0])
        self.assertIn(f"--hint=string:x-bromigos-collapse:{KEY}", calls[0])
        self.assertNotIn("--wait", calls[0])
        self.assertIn("--replace-id=42", calls[1])
        self.assertIn("--action=default=Open", calls[1])
        argv = run.call_args[0][0]
        self.assertIn("org.freedesktop.Notifications.CloseNotification", argv)
        self.assertEqual(argv[-1], "42")


class NotifyCommandTest(unittest.TestCase):
    def run_bin(self, *args):
        tmp = tempfile.mkdtemp()
        e = dict(os.environ, XDG_RUNTIME_DIR=tmp, XDG_STATE_HOME=tmp, XDG_CONFIG_HOME=tmp, TZ="America/Los_Angeles",
                 BROMIGOS_GHOSTS_CONFIG=os.path.join(tmp, "none.toml"), BROMIGOS_SHIFT_DEMO=FIXTURE)
        try:
            return subprocess.run([sys.executable, BIN, *args], capture_output=True, text=True, env=e, timeout=60)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @unittest.skipIf(D.S is None, "the shift's reader isn't in this checkout")
    def test_read_and_set(self):
        r = self.run_bin("notify", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        self.assertEqual(d["tenants"]["example-co"]["completions"], "digest")
        self.assertEqual(d["zone"], "America/Los_Angeles")
        r = self.run_bin("notify", "set", "example-co", "--quiet", "23:00-06:30", "--requests-in-quiet", "on")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Saved example-co", r.stdout)
        for bad in (("--quiet", "25:00-07:00"), ("--completions", "loud"), ("--digest-at", "8am"), ("--nope", "x")):
            self.assertEqual(self.run_bin("notify", "set", "example-co", *bad).returncode, 2, bad)

    @unittest.skipIf(D.S is None, "the shift's reader isn't in this checkout")
    def test_outside_to_slack_or_discord(self):
        """--outside and --outside-every: the store's `outbound`, {what, cadence} or null for off."""
        r = self.run_bin("notify")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("to Slack or Discord: off", r.stdout, "off unless the founder turns it on")
        r = self.run_bin("notify", "set", "example-co", "--outside", "lead_decided,reserved", "--outside-every", "hourly")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("reserved, lead_decided (hourly)", r.stdout)
        self.assertIn("--name notify_slack --test", r.stdout)
        r = self.run_bin("notify", "set", "example-co", "--outside", "off")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("None of your own notices go to example-co's Slack or Discord", r.stdout)
        for bad in (("--outside", "money"), ("--outside", ""), ("--outside", "tags,nope"), ("--outside-every", "daily"),
                    ("--outside-every", "hourly"), ("--outside", "off", "--outside-every", "now")):
            r = self.run_bin("notify", "set", "example-co", *bad)
            self.assertEqual(r.returncode, 2, bad)
        self.assertIn("Add --outside KINDS", self.run_bin("notify", "set", "example-co", "--outside-every", "now").stderr)

    @unittest.skipIf(D.S is None, "the shift's reader isn't in this checkout")
    def test_must_see_is_the_companys_switch(self):
        r = self.run_bin("notify", "set", "example-co", "--must-see", "stuck", "off")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("example-co's must-see stuck notices are off, for every founder, on the record.", r.stdout)
        self.assertNotIn("Saved", r.stdout, "a company switch alone leaves your own settings as they are")
        for bad in (("--must-see", "stuck"), ("--must-see", "tags", "on"), ("--must-see", "money", "maybe")):
            self.assertEqual(self.run_bin("notify", "set", "example-co", *bad).returncode, 2, bad)


class OutsideSettingTest(unittest.TestCase):
    """What `notify set` sends the store: the founder's other settings kept, `outbound` set."""

    @classmethod
    def setUpClass(cls):
        from importlib.machinery import SourceFileLoader
        import types
        loader = SourceFileLoader("bromigos_shift_cmd", BIN)
        cls.M = types.ModuleType(loader.name)
        cls.M.__file__ = BIN
        loader.exec_module(cls.M)

    class Src:
        def __init__(self, tenants):
            self.tenants, self.put = tenants, None

        def notify_prefs(self):
            return {"tenants": json.loads(json.dumps(self.tenants))}

        def set_notify_prefs(self, tenants):
            self.put = tenants

        def set_must_see(self, tenant, kind, on):
            self.switched = (tenant, kind, on)
            return {"status": "switched"}

    def set(self, tenants, *args):
        src = self.Src(tenants)
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            code = self.M.notify_set(src, ["example-co", *args])
        return code, src.put

    def test_kinds_in_the_stores_order_and_now_by_default(self):
        code, put = self.set({"example-co": {"completions": "digest"}}, "--outside", "tags,reserved")
        self.assertEqual(code, 0)
        self.assertEqual(put["example-co"], {"completions": "digest", "outbound": {"what": ["reserved", "tags"], "cadence": "now"}})

    def test_all_and_every(self):
        code, put = self.set({}, "--outside", "all", "--outside-every", "digest")
        self.assertEqual(put["example-co"]["outbound"], {"what": ["reserved", "tags", "lead_decided", "digest"], "cadence": "digest"})

    def test_every_alone_keeps_the_kinds_and_kinds_alone_keep_the_cadence(self):
        was = {"example-co": {"outbound": {"what": ["tags"], "cadence": "hourly"}}}
        self.assertEqual(self.set(was, "--outside-every", "now")[1]["example-co"]["outbound"], {"what": ["tags"], "cadence": "now"})
        self.assertEqual(self.set(was, "--outside", "digest")[1]["example-co"]["outbound"], {"what": ["digest"], "cadence": "hourly"})

    def test_off_is_null_and_nothing_is_sent_on_a_bad_value(self):
        was = {"example-co": {"outbound": {"what": ["tags"], "cadence": "hourly"}}, "other-co": {"completions": "off"}}
        code, put = self.set(was, "--outside", "off")
        self.assertIsNone(put["example-co"]["outbound"])
        self.assertEqual(put["other-co"], {"completions": "off"}, "other companies' settings go back as they were")
        self.assertEqual(self.set(was, "--outside", "money"), (2, None))
        self.assertEqual(self.set({}, "--outside-every", "now"), (2, None))

    def test_must_see_with_your_own_setting(self):
        src = self.Src({})
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            code = self.M.notify_set(src, ["example-co", "--must-see", "money", "on", "--outside", "tags"])
        self.assertEqual(code, 0)
        self.assertEqual(src.switched, ("example-co", "money", True))
        self.assertEqual(src.put["example-co"]["outbound"], {"what": ["tags"], "cadence": "now"})

    def test_listing_words(self):
        self.assertEqual(self.M.outside_words(None), "off")
        self.assertEqual(self.M.outside_words({"what": ["lead_decided", "reserved"], "cadence": "hourly"}),
                         "reserved, lead_decided (hourly)")


if __name__ == "__main__":
    unittest.main()
