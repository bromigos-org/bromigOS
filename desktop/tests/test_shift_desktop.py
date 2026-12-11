"""The shift on the desktop (bromigos_shiftdesk, bromigos shift, Peek's choice, the window's
route): the snapshot the bar, Peek, the panel and the decks share; the bar's reading; every
entry point opening one route; the settings files. From the example-co fixture and stand-ins,
nothing shown on a screen. With GTK 4 and weston installed, the window and Peek are also
drawn offscreen (a private headless weston), from the fixture.

    cd desktop && PYTHONPATH=lib python -m unittest discover -s tests -p 'test_shift_desktop.py'
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
DESKTOP = os.path.dirname(HERE)
ROOT = os.path.dirname(DESKTOP)
sys.path.insert(0, os.path.join(DESKTOP, "lib"))
FIXTURE = os.path.join(ROOT, "homelab", "tests", "fixtures", "shift", "example-co.json")
BIN = os.path.join(DESKTOP, "bin", "bromigos-shift")

import bromigos_shiftdesk as D  # noqa: E402


@unittest.skipIf(D.S is None, "the shift's reader (homelab/lib) isn't in this checkout")
class SnapshotTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": self.tmp, "XDG_STATE_HOME": self.tmp,
                                                "XDG_CONFIG_HOME": self.tmp,
                                                "BROMIGOS_GHOSTS_CONFIG": os.path.join(self.tmp, "ghosts.toml")})
        self.env.start()
        os.environ.pop("BROMIGOS_SHIFT_DEMO", None)

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_fetch_from_the_fixture(self):
        snap = D.fetch(demo=FIXTURE)
        self.assertIsNone(snap["error"])
        self.assertEqual(snap["tenant"], "example-co")
        self.assertEqual(snap["tenants"], ["example-co"])
        self.assertEqual(snap["counts"]["needs_you"], 1)
        self.assertEqual(snap["rows"][0]["short"], "GS-231")
        self.assertTrue(all(r["route"].startswith("/c/example-co/s/ses_") for r in snap["rows"]))
        # the local session's Herdr pane, for the Swarm deck
        self.assertEqual(snap["herdr"], {"3": "/c/example-co/s/ses_" + "d" * 26})
        self.assertFalse(any("%" in a["words"] for a in snap["usage"]))

    def test_not_set_up_hides_the_bar(self):
        snap = D.snapshot(max_age=0)
        self.assertTrue(snap["setup"])
        self.assertEqual(D.bar(snap)["text"], "")

    def test_cache_and_a_failed_read_keeps_the_last_good_rows(self):
        good = D.fetch(demo=FIXTURE)
        calls = []

        def ok():
            calls.append(1)
            return dict(good, read_at=time.time())
        self.assertEqual(D.snapshot(max_age=60, fetcher=ok)["tenant"], "example-co")
        D.snapshot(max_age=60, fetcher=ok)
        self.assertEqual(len(calls), 1, "a young snapshot is read from the cache")
        bad = D.snapshot(max_age=0, fetcher=lambda: D._empty("Can't reach the session store (refused).", 4))
        self.assertTrue(bad["stale"])
        self.assertEqual(bad["rows"][0]["short"], "GS-231")
        self.assertIn("refused", D.bar(bad)["tooltip"])

    def test_demo_never_touches_the_shared_cache(self):
        D.snapshot(demo=FIXTURE)
        self.assertFalse(os.path.exists(D.cache_path()))

    def test_bar_reading(self):
        snap = dict(D.fetch(demo=FIXTURE), all=None)     # one company (a store with no Command Center)
        doc = D.bar(snap, {"bar": True, "unread": True}, motion="full")
        self.assertIn(f"<span color='{D.NEED}' size='small'>●</span> 1", doc["text"])
        self.assertIn(f"<span color='{D.WORK}' size='small'>●</span> 3", doc["text"])
        self.assertIn(f"<span color='{D.UNREAD}' size='small'>●</span> 6", doc["text"])
        self.assertNotIn("SHIFT", doc["text"], "the island has no label: its name is the sentence")
        self.assertEqual(doc["class"], "need", "the first read is no change: no spark")
        first = doc["tooltip"].splitlines()[0]
        self.assertEqual(first, "example-co: 1 needs you, 3 working, 6 unread")
        self.assertIn("Click for Peek", doc["tooltip"])
        self.assertNotIn("6 unread", D.bar(snap, {"bar": True, "unread": False})["tooltip"].splitlines()[0])
        self.assertEqual(D.bar(snap, {"bar": False, "unread": True})["text"], "")
        err = D.bar(D._empty("Can't reach the session store.", 4))
        self.assertIn("–", err["text"])
        self.assertTrue(err["tooltip"].startswith("The shift can't be read"))

    def test_an_expired_sign_in_says_sign_in_again(self):
        """Not a muted dash or an empty island: the bar says what to do, and the tooltip how."""
        class Expired:
            def me(self):
                raise D.S.SignInNeeded("Your Bromigos sign-in expired. Run `bromigos login` to sign in again.")
        snap = D.fetch(src=Expired())
        self.assertTrue(snap["signin"])
        doc = D.bar(snap, {"bar": True, "unread": True})
        self.assertIn("Sign in again", doc["text"])
        self.assertIn("signin", doc["class"])
        self.assertIn("bromigos login", doc["tooltip"])
        # the last good rows kept from before still give way to it
        self.assertIn("Sign in again", D.bar(dict(D.fetch(demo=FIXTURE), signin=True, stale=True))["text"])

    def test_bar_counts_every_company(self):
        snap = D.fetch(demo=FIXTURE)
        self.assertEqual(snap["all"]["needs_you"], 6)
        self.assertEqual([(c["name"], c["needs"]) for c in snap["all"]["companies"]], [("Example Co", 4), ("Other Co", 2)])
        doc = D.bar(snap, {"bar": True, "unread": True}, motion="reduced")
        self.assertIn(f"<span color='{D.NEED}' size='small'>●</span> 6", doc["text"])
        first = doc["tooltip"].splitlines()[0]
        self.assertEqual(first, "All companies: 6 need you (Example Co 4, Other Co 2), 4 working, 6 unread in example-co")
        self.assertIn("Needs you: Example Co · A music licence", doc["tooltip"])

    def test_one_spark_when_the_counts_change(self):
        snap = dict(D.fetch(demo=FIXTURE), all=None)
        pref = {"bar": True, "unread": True}
        self.assertNotIn("spark", D.bar(snap, pref, motion="full")["class"])
        quieter = dict(snap, counts=dict(snap["counts"], needs_you=0))
        self.assertIn("spark", D.bar(quieter, pref, motion="full")["class"])
        self.assertNotIn("spark", D.bar(quieter, pref, motion="full")["class"], "once, then still")
        self.assertNotIn("spark", D.bar(snap, pref, motion="reduced")["class"], "reduced motion: no spark")
        self.assertEqual(D.sentence(dict(snap, counts={})), "example-co: all clear")

    def test_every_entry_point_opens_one_route(self):
        argv = []
        with mock.patch.object(D, "spawn", lambda a: argv.append(a) or True), \
                mock.patch.object(D, "_bromigos", lambda: "/usr/bin/bromigos"):
            D.open_route("/c/example-co/s/GS-226/event/6")
            D.open_route(ref="example-co/app#211")
            D.open_route()
        self.assertEqual(argv, [["/usr/bin/bromigos", "shift", "open", "/c/example-co/s/GS-226/event/6"],
                                ["/usr/bin/bromigos", "shift", "open", "--ref", "example-co/app#211"],
                                ["/usr/bin/bromigos", "shift", "open"]])

    def test_places_open_where_they_live(self):
        ran = []
        with mock.patch.object(D, "spawn", lambda a: ran.append(a) or True), \
                mock.patch.object(D, "open_url", lambda u: ran.append(["open_url", u]) or True):
            self.assertIn("Opening", D.open_place({"open": "https://github.com/example-co/app/pull/212",
                                                   "label": "GitHub"}))
            with mock.patch.object(D, "brodec_installed", lambda: False):
                words = D.open_place({"open": "brodec:job/0193a1b2", "label": "BRODEC"})
        self.assertEqual(ran, [["open_url", "https://github.com/example-co/app/pull/212"]])
        self.assertIn("job 0193a1b2", words)

    def test_prefs_and_the_store_config(self):
        p = os.path.join(self.tmp, "shift.toml")
        self.assertEqual(D.prefs(p), {"bar": True, "unread": True})
        D.save_prefs({"unread": False, "nonsense": 1}, p)
        self.assertEqual(D.prefs(p), {"bar": True, "unread": False})
        g = os.environ["BROMIGOS_GHOSTS_CONFIG"]
        with open(g, "w") as f:
            f.write('# mine\nurl = "https://old.example.com"\nwatch_after = 3\n')
        D.save_store(url="https://sessions.example.com/", company="example-co")
        with open(g) as f:
            text = f.read()
        self.assertIn('url = "https://sessions.example.com"', text)
        self.assertIn('company = "example-co"', text)
        self.assertIn("watch_after = 3", text)
        self.assertNotIn("old.example.com", text)
        with self.assertRaises(ValueError):
            D.save_store(url="file:///etc/passwd")
        with self.assertRaises(ValueError):
            D.save_store(company="Not A Slug")


class PeekChoiceTest(unittest.TestCase):
    def test_peek_groups_rows_once(self):
        try:
            import bromigos_shiftpeek as P
        except Exception as e:                                    # noqa: BLE001 - no GTK 4 here
            self.skipTest(f"Peek's module doesn't load here: {e}")
        rows = [{"id": "a", "lane": "needs_you", "unread": True}, {"id": "b", "lane": "working", "unread": True},
                {"id": "c", "lane": "finished", "unread": True}, {"id": "d", "lane": "waiting", "unread": False}]
        g = P.groups(rows, skip="a")
        self.assertEqual({k: [r["id"] for r in v] for k, v in g.items()},
                         {"needs_you": [], "working": ["b"], "unread": ["c"]})

    def test_peek_leads_with_who_moves_next(self):
        try:
            import bromigos_shiftpeek as P
        except Exception as e:                                    # noqa: BLE001 - no GTK 4 here
            self.skipTest(f"Peek's module doesn't load here: {e}")
        rows = [{"id": "a", "lane": "working", "unread": False}, {"id": "b", "lane": "finished", "unread": True},
                {"id": "c", "lane": "needs_you", "unread": False}]
        self.assertEqual(P.pick(rows)["id"], "c")
        self.assertEqual(P.pick(rows[:2])["id"], "b")
        self.assertEqual(P.pick(rows[:1])["id"], "a")
        self.assertIsNone(P.pick([]))


@unittest.skipIf(D.S is None, "the shift's reader isn't in this checkout")
class WindowWordsTest(unittest.TestCase):
    """What the window says from evidence alone: checks as pills, never the ghost's own claims
    as checked, and how long a session worked."""

    def load(self):
        try:
            import bromigos_shiftwin as W
        except Exception as e:                                    # noqa: BLE001 - no GTK 4 here
            self.skipTest(f"the window's module doesn't load here: {e}")
        with open(FIXTURE) as f:
            return W, json.load(f)["tenants"]["example-co"]

    def test_evidence_from_receipts_and_reviews(self):
        W, t = self.load()
        ev = W.evidence(t["events"]["ses_ffffffffffffffffffffffffff"])
        kinds = [(x["kind"], x["text"]) for x in ev]
        self.assertIn(("ok", "CI passed"), kinds)
        self.assertIn(("amber", "Not checked: Live release"), kinds)
        self.assertIn(("ok", "Review: Reviewer · Ruth approved"), kinds)
        ev = W.evidence(t["events"]["ses_bbbbbbbbbbbbbbbbbbbbbbbbbb"])
        self.assertIn(("failed", "Review: Reviewer · Ruth blocking"), [(x["kind"], x["text"]) for x in ev])
        self.assertIn(("pending", "41 tests passed"), [(x["kind"], x["text"]) for x in ev],
                      "a ghost's own summary is claimed, not checked")

    def test_worked(self):
        W, _ = self.load()
        self.assertEqual(W.worked({"opened_at": "2026-11-29T08:00:00Z", "closed_at": "2026-11-29T08:31:00Z"}),
                         "Worked 31m")
        self.assertEqual(W.worked({"opened_at": "2026-11-29T08:00:00Z", "closed_at": "2026-11-29T11:09:00Z"}),
                         "Worked 3h 9m")
        self.assertEqual(W.worked({}), "Work")


class TourTest(unittest.TestCase):
    def test_five_steps_and_no_made_up_numbers(self):
        try:
            import bromigos_shifttour as T
        except Exception as e:                                    # noqa: BLE001 - no GTK 4 here
            self.skipTest(f"the tour's module doesn't load here: {e}")
        self.assertEqual(len(T.STEPS), 5)
        for title, glyph, today, proposed, label, what, hint in T.STEPS:
            self.assertTrue(today and proposed and hint, title)
            self.assertFalse(any(ch.isdigit() for ch in today + proposed + label), f"{title}: a number in the tour")
            self.assertIn(what[0], ("vector", "settings", "peek", "window", "last"))


class CommandTest(unittest.TestCase):
    def run_bin(self, *args, env=None):
        tmp = tempfile.mkdtemp()
        e = dict(os.environ, XDG_RUNTIME_DIR=tmp, XDG_STATE_HOME=tmp, XDG_CONFIG_HOME=tmp,
                 BROMIGOS_GHOSTS_CONFIG=os.path.join(tmp, "none.toml"))
        e.pop("BROMIGOS_SHIFT_DEMO", None)
        e.update(env or {})
        try:
            return subprocess.run([sys.executable, BIN, *args], capture_output=True, text=True, env=e, timeout=60)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_help(self):
        r = self.run_bin("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("bromigos shift", r.stdout)
        r = self.run_bin("open", "%u", "--help")              # the launcher entry's Exec, with --help
        self.assertEqual(r.returncode, 0)

    def test_bar_without_a_store_is_hidden(self):
        r = self.run_bin("bar")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["text"], "")

    @unittest.skipIf(D.S is None, "the shift's reader isn't in this checkout")
    def test_status_from_the_demo(self):
        r = self.run_bin("status", "--json", env={"BROMIGOS_SHIFT_DEMO": FIXTURE})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["tenant"], "example-co")
        r = self.run_bin("status", env={"BROMIGOS_SHIFT_DEMO": FIXTURE})
        self.assertIn("GS-226", r.stdout)

    def test_bad_input(self):
        self.assertEqual(self.run_bin("nonsense").returncode, 2)


def _gtk4():
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        return True
    except (ImportError, ValueError):
        return False


@unittest.skipUnless(D.S is not None and shutil.which("weston") and _gtk4(), "needs GTK 4 and weston (headless)")
class OffscreenTest(unittest.TestCase):
    """The window and Peek drawn from the fixture on a private headless weston: nothing reaches
    a desktop. SHIFT_SHOTS=DIR keeps the pictures."""

    def draw(self, *args, name=None):
        tmp = tempfile.mkdtemp()
        run = os.path.join(tmp, "run")
        os.makedirs(run, mode=0o700)
        out = os.path.join(os.environ.get("SHIFT_SHOTS") or tmp, f"shift-{name or args[0]}.png")
        env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY",
                                                                  "HYPRLAND_INSTANCE_SIGNATURE")}
        env.update(XDG_RUNTIME_DIR=run, HOME=tmp, XDG_STATE_HOME=tmp, XDG_CONFIG_HOME=tmp)
        w = subprocess.Popen(["weston", "--backend=headless", "--renderer=pixman", "--shell=kiosk", "--width=1400",
                              "--height=900", "--socket=shift-test", "--idle-time=0"], env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                if os.path.exists(os.path.join(run, "shift-test")):
                    break
                time.sleep(0.05)
            env.update(WAYLAND_DISPLAY="shift-test", GDK_BACKEND="wayland", GSK_RENDERER="cairo", NO_AT_BRIDGE="1",
                       DBUS_SESSION_BUS_ADDRESS="disabled:")
            r = subprocess.run([sys.executable, BIN, "render", args[0], out, "--demo", FIXTURE, *args[1:]], env=env,
                               capture_output=True, text=True, timeout=90)
            self.assertEqual(r.returncode, 0, r.stderr[-800:])
            self.assertGreater(os.path.getsize(out), 10000)
        finally:
            w.terminate()
            w.wait(5)
            if not os.environ.get("SHIFT_SHOTS"):
                shutil.rmtree(tmp, ignore_errors=True)

    def test_window_at_an_event(self):
        self.draw("window", "--route", "/c/example-co/s/GS-226/event/6")

    def test_peek(self):
        self.draw("peek")

    def test_the_answer_sheet_of_a_reserved_request(self):
        self.draw("window", "--route", "/c/example-co/s/GS-231/request/Q-42", name="answer-reserved")

    def test_the_answer_sheet(self):
        self.draw("window", "--route", "/c/example-co/s/GS-231/request/Q-41", name="answer")

    def test_the_mailbox_of_a_session_registered_here(self):
        self.draw("window", "--route", "/c/example-co/s/GS-235", name="mailbox")

    def test_the_proof_shelf(self):
        self.draw("window", "--route", "/c/example-co/s/GS-214", name="proof-shelf")

    def test_a_ghosts_profile_and_the_crew(self):
        self.draw("window", "--route", "/c/example-co/s/GS-226", "--profile", "builder", name="profile")
        self.draw("window", "--route", "/c/example-co/s/GS-226", "--crew", name="crew")

    def test_the_tour_over_the_window(self):
        self.draw("window", "--tour", "3")

    def test_the_command_center(self):
        self.draw("window", name="command-center")                   # the window opens on it

    def test_the_calendar_week_day_and_month(self):
        self.draw("window", "--route", "calendar", name="calendar-week")
        self.draw("window", "--route", "calendar/day", name="calendar-day")
        self.draw("window", "--route", "calendar/month", name="calendar-month")

    def test_the_crew_page(self):
        self.draw("window", "--route", "crew", name="crew-page")


if __name__ == "__main__":
    unittest.main()
