"""The dashboard's SHIFT tab (shifttab.py) driven by Textual's pilot on the example-co fixture
(fixtures/shift/example-co.json): wide and narrow terminals, next
unread, the raw stream, attach, a store that isn't set up, and other people's text.

    PYTHONPATH=lib:../lib python -m unittest discover -s tests -p 'test_lab_shift.py'
    SHIFT_SHOTS=DIR …          also write each screen as SVG into DIR
"""
import asyncio
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
FIXTURE = os.path.join(HERE, "fixtures", "shift", "example-co.json")

try:
    import textual
    from bromigos_homelab import shift as S
    from bromigos_homelab import shifttab, tui
    import test_lab_tui
except ImportError:
    textual = None


class Source(test_lab_tui.Fixture if textual else object):
    """The recorded lab, plus a shift from a fixture (or the error a store would give)."""

    shift_error = None
    shift_file = FIXTURE

    def shift_source(self):
        if self.shift_error:
            raise self.shift_error
        return S.FixtureSource(self.shift_file)


def _busy(app):
    """What the app still has to do: a worker running, or a message or callback waiting anywhere."""
    if any(not w.is_finished for w in app.workers):
        return True
    pumps = [app]
    for screen in app.screen_stack:
        pumps += list(screen.walk_children(with_self=True))
    return any(p.message_queue_size or getattr(p, "_next_callbacks", None) for p in pumps)


async def settle(app, pilot, until=lambda: True, tries=500):
    """Wait, without a guessed delay, until `until()` holds and the app has nothing left to do.
    Each try is one pilot.pause(): a turn of the event loop until the process is idle."""
    calm = 0
    for _ in range(tries):
        await pilot.pause()
        await pilot.wait_for_scheduled_animations()
        calm = calm + 1 if until() and not _busy(app) else 0
        if calm >= 2:                                       # twice in a row: nothing was about to start
            return
    raise AssertionError(f"the app didn't settle in {tries} tries")


@unittest.skipIf(textual is None, "python-textual isn't installed")
class ShiftTabTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = Source()
        cls._theme = mock.patch.object(tui, "bromigos_theme", lambda: tui.Theme(
            name="bromigos", primary="#39ff14", secondary="#9cff8a", accent="#3fe0c5", warning="#d4af37",
            error="#ff766f", success="#39ff14", foreground="#c4f5bb", background="#000500",
            surface="#001300", panel="#003b00", dark=True))
        cls._theme.start()
        import json
        cls.tmp = tempfile.TemporaryDirectory(prefix="shift-tab-")
        with open(FIXTURE) as f:
            d = json.load(f)
        d["tenants"]["example-co"].pop("requests", None)
        cls.no_requests = os.path.join(cls.tmp.name, "no-requests.json")   # the sessions alone
        with open(cls.no_requests, "w") as f:
            json.dump(d, f)

    @classmethod
    def tearDownClass(cls):
        cls._theme.stop()
        cls.tmp.cleanup()

    def setUp(self):
        self.state = tempfile.TemporaryDirectory()
        self.seen = S.Seen(os.path.join(self.state.name, "shift.json"))
        self.fx.shift_error = None
        self.fx.shift_file = self.no_requests
        self.opened = []

    def tearDown(self):
        self.state.cleanup()

    def run_app(self, steps, size=(150, 46), shot=None):
        app = tui.LabApp(source=self.fx, interval=3600, initial="shift", shift_seen=self.seen)
        timers = []                                         # the app's intervals (the jobs reload every 2 s)
        set_interval = app.set_interval

        def keep(*a, **k):
            timers.append(set_interval(*a, **k))
            return timers[-1]
        app.set_interval = keep

        async def go():
            async with app.run_test(size=size) as pilot:
                pane = app.query_one("#shiftpane", shifttab.ShiftPane)
                pane.opener = lambda place, _app: self.opened.append(place["open"]) or ""
                async def close():
                    for t in timers:                        # nothing new starts while it closes
                        t.stop()
                    await settle(app, pilot)                # nor lands after: drain what's pending
                try:
                    await settle(app, pilot, lambda: pane.read_at is not None)   # the first read is shown
                    await steps(app, pilot, pane)
                    if shot and os.environ.get("SHIFT_SHOTS"):
                        with open(os.path.join(os.environ["SHIFT_SHOTS"], shot), "w") as f:
                            f.write(app.export_screenshot())
                except BaseException:                       # a step failed: close anyway, and show the
                    try:                                    # step's error, not one from the close after it
                        await close()
                    except Exception:
                        pass
                    raise
                await close()                               # the steps passed: a failed close fails the test
        asyncio.run(go())
        return app

    def test_wide_list_and_session(self):
        seen = {}

        async def steps(app, pilot, pane):
            seen["top"] = str(app.query_one("#shift-top").render())
            lst = app.query_one("#shift-list", shifttab.ShiftList)
            seen["focused"] = lst.has_focus
            seen["first"] = lst.selected()
            seen["hints"] = [h for h, i in zip(lst.hints, lst.ids) if i]
            await pilot.press("j", "j")
            await settle(app, pilot)
            seen["head"] = str(app.query_one("#shift-head").render())
            seen["caps"] = str(app.query_one("#shift-caps").render())
            seen["usage"] = str(app.query_one("#shift-usage").render())
            seen["log"] = "\n".join(str(x) for x in app.query_one("#shift-log").lines)
        self.run_app(steps, shot="shift-wide.svg")
        self.assertIn("example-co · 1 needs you · 3 working", seen["top"])
        self.assertIn("gh-ledger stopped reporting", seen["top"])      # the fixture's stale writer
        self.assertTrue(seen["focused"])
        self.assertTrue(seen["first"].startswith("ses_a"), "the cursor starts on the first session, not a heading")
        self.assertTrue(all(seen["hints"]), "every row has a hover hint")
        self.assertIn("Fix the signup confirm link", seen["head"])
        self.assertIn("Blocking finding", seen["head"])
        self.assertIn("Check token expiry", seen["head"])
        self.assertIn("Screen isn't recorded for fleet runs.", seen["caps"])
        self.assertIn("No transcript was captured; open the run log.", seen["caps"])
        self.assertIn("unknown · source 4m old", seen["usage"])
        self.assertNotIn("%", seen["usage"])
        self.assertIn("Review", seen["log"])

    def test_command_center_band(self):
        seen = {}
        self.fx.shift_file = FIXTURE                      # the fixture with its Command Center beside it

        async def steps(app, pilot, pane):
            seen["band"] = str(app.query_one("#shift-cc").render())
            seen["shown"] = not app.query_one("#shift-cc").has_class("-none")
            await pilot.press("c")
            await settle(app, pilot)
            seen["open"] = str(app.query_one("#shift-cc").render())
        self.run_app(steps, size=(160, 50), shot="shift-command-center.svg")
        self.assertTrue(seen["shown"])
        for words in ("ALL COMPANIES", "NEEDS YOU", "NOW", "COMING UP", "DONE", "Example Co", "Other Co", "REDLINE"):
            self.assertIn(words, seen["band"])
        self.assertIn("c closes", seen["open"])
        self.assertGreater(seen["open"].count("\n"), seen["band"].count("\n"))

    def test_no_command_center_no_band(self):
        seen = {}

        async def steps(app, pilot, pane):
            seen["hidden"] = app.query_one("#shift-cc").has_class("-none")
        self.run_app(steps)
        self.assertTrue(seen["hidden"], "an older store (no Command Center): the shift as it was")

    def test_raw_stream_and_back(self):
        seen = {}

        async def steps(app, pilot, pane):
            await pilot.press("tab")
            await settle(app, pilot)
            seen["raw"] = "\n".join(str(x) for x in app.query_one("#shift-log").lines)
            await pilot.press("tab")
            await settle(app, pilot)
            seen["events"] = "\n".join(str(x) for x in app.query_one("#shift-log").lines)
        self.run_app(steps)
        self.assertIn('"type":"session.opened"', seen["raw"])
        self.assertNotIn('"type":', seen["events"])

    def test_next_unread_marks_what_was_read(self):
        seen = {}

        async def steps(app, pilot, pane):
            lst = app.query_one("#shift-list", shifttab.ShiftList)
            first = lst.selected()
            await pilot.press("n")
            await settle(app, pilot)
            seen["moved"] = lst.selected() != first
            seen["marked"] = self.seen.all("example-co")
        self.run_app(steps)
        self.assertTrue(seen["moved"])
        self.assertGreaterEqual(len(seen["marked"]), 2, "the sessions shown are marked read here")
        self.assertEqual(self.seen.last()[0], "example-co")

    def test_narrow_takes_turns(self):
        seen = {}

        async def steps(app, pilot, pane):
            seen["narrow"] = pane.has_class("-narrow")
            right = app.query_one("#shift-right")
            seen["right_before"] = right.display and right.region.width > 0
            await pilot.press("j", "j", "space")           # space peeks: the session takes the screen
            await settle(app, pilot)
            seen["left_after"] = app.query_one("#shift-left").region.width
            seen["head"] = str(app.query_one("#shift-head").render())
            await pilot.press("escape")
            await settle(app, pilot)
            seen["back"] = app.query_one("#shift-list").has_focus
            seen["detail"] = pane.has_class("-detail")
        self.run_app(steps, size=(80, 24), shot="shift-narrow.svg")
        self.assertTrue(seen["narrow"])
        self.assertFalse(seen["right_before"])
        self.assertEqual(seen["left_after"], 0)
        self.assertIn("Fix the signup confirm link", seen["head"])
        self.assertTrue(seen["back"])
        self.assertFalse(seen["detail"])

    def test_attach_opens_the_native_place(self):
        async def steps(app, pilot, pane):
            await pilot.press("j", "j")                    # GS-226: GitHub and Plane
            await settle(app, pilot)
            await pilot.press("a")
            await settle(app, pilot)
            self.assertIsInstance(app.screen, shifttab.Attach)
            await pilot.press("enter")
            await settle(app, pilot)
            await pilot.press("k")                          # GS-235: one place, a Herdr pane
            await settle(app, pilot)
            await pilot.press("a")
            await settle(app, pilot)
        self.run_app(steps)
        self.assertEqual(self.opened[0], "https://github.com/example-co/app/issues/211")
        self.assertEqual(self.opened[1], "herdr:pane/3")

    def test_filter(self):
        seen = {}

        async def steps(app, pilot, pane):
            await pilot.press("slash")
            await settle(app, pilot)
            await pilot.press(*"signup", "enter")
            await settle(app, pilot)
            seen["ids"] = [i for i in app.query_one("#shift-list").ids if i]
        self.run_app(steps)
        self.assertEqual(len(seen["ids"]), 1)

    def test_not_set_up_says_why_and_shows_nothing_made_up(self):
        self.fx.shift_error = S.NotSetUp()
        seen = {}

        async def steps(app, pilot, pane):
            seen["top"] = str(app.query_one("#shift-top").render())
            seen["rows"] = [i for i in app.query_one("#shift-list").ids if i]
            seen["usage"] = str(app.query_one("#shift-usage").render())
        self.run_app(steps)
        self.assertIn("No session store is set up", seen["top"])
        self.assertEqual(seen["rows"], [])
        self.assertEqual(seen["usage"], "")

    def test_other_peoples_text_is_never_markup(self):
        import json
        with open(self.no_requests) as f:
            d = json.load(f)
        s = d["tenants"]["example-co"]["sessions"][0]
        s["title"] = "[bold red]boom[/] \x1b[2J [link=https://x.example]x[/link]"
        s["capabilities"]["screen"]["say"] = "[blink]look[/blink]"
        p = os.path.join(self.state.name, "hostile.json")
        with open(p, "w") as f:
            json.dump(d, f)
        self.fx.shift_file = p
        seen = {}

        async def steps(app, pilot, pane):
            lst = app.query_one("#shift-list", shifttab.ShiftList)
            seen["cells"] = [lst.get_row_at(r) for r in range(lst.row_count)]
            seen["caps"] = app.query_one("#shift-caps").render()
        self.run_app(steps)
        text = " ".join(str(c) for row in seen["cells"] for c in row)
        self.assertIn("[bold red]boom", text)
        self.assertNotIn("\x1b", text)
        self.assertIn("[blink]look[/blink]", str(seen["caps"]))

    def test_requests_head_needs_you(self):
        self.fx.shift_file = FIXTURE
        seen = {}

        async def steps(app, pilot, pane):
            lst = app.query_one("#shift-list", shifttab.ShiftList)
            seen["first"] = lst.selected()
            seen["ids"] = [i for i in lst.ids if i]
            seen["hints"] = dict(zip(lst.ids, lst.hints))
            seen["top"] = str(app.query_one("#shift-top").render())
            await settle(app, pilot)
            seen["head"] = str(app.query_one("#shift-head").render())
            seen["caps"] = str(app.query_one("#shift-caps").render())
        self.run_app(steps, shot="shift-requests.svg")
        self.assertEqual(seen["first"], "req:Q-42", "the request that expires first heads Needs you")
        self.assertIn("example-co · 2 requests · 1 needs you", seen["top"])
        self.assertEqual(seen["ids"][:3], ["req:Q-42", "req:Q-41", "ses_aaaaaaaaaaaaaaaaaaaaaaaaaa"])
        self.assertIn("Only the owner answers it", seen["hints"]["req:Q-42"])
        self.assertIn("Money", seen["head"])
        self.assertIn("reserved: only the owner answers", seen["head"])
        self.assertIn("Asked by DEEPWIRE on GS-231", seen["head"])
        self.assertIn("$24", seen["head"])
        self.assertIn("a answers it", seen["caps"])

    def test_a_answers_a_request(self):
        self.fx.shift_file = FIXTURE
        seen = {}

        async def steps(app, pilot, pane):
            await pilot.press("j")                          # Q-41: a direction question
            await settle(app, pilot)
            await pilot.press("a")
            await settle(app, pilot)
            seen["dialog"] = type(app.screen).__name__
            await pilot.click("#opt-0")                     # From support (recommended)
            await settle(app, pilot)
            seen["answered"] = list(getattr(pane.src, "answered", []))
            seen["first"] = app.query_one("#shift-list", shifttab.ShiftList).selected()
        self.run_app(steps)
        self.assertEqual(seen["dialog"], "Answer")
        self.assertEqual(seen["answered"], [("example-co", "Q-41", "support", None)])
        self.assertNotEqual(seen["first"], "req:Q-41", "an answered request leaves Needs you")

    def test_reserved_needs_its_id_typed(self):
        self.fx.shift_file = FIXTURE
        seen = {}

        async def steps(app, pilot, pane):
            await pilot.press("a")                          # Q-42: money, reserved
            await settle(app, pilot)
            if os.environ.get("SHIFT_SHOTS"):
                with open(os.path.join(os.environ["SHIFT_SHOTS"], "shift-answer-dialog.svg"), "w") as f:
                    f.write(app.export_screenshot())
            await pilot.click("#opt-1")                     # Use a free track, without typing Q-42
            await settle(app, pilot)
            seen["still"] = type(app.screen).__name__
            seen["before"] = list(getattr(pane.src, "answered", []))
            app.screen.query_one("#answer-confirm").value = "q-42"
            await pilot.click("#opt-1")
            await settle(app, pilot)
            seen["after"] = list(getattr(pane.src, "answered", []))
        self.run_app(steps, shot="shift-answer.svg")
        self.assertEqual(seen["still"], "Answer")
        self.assertEqual(seen["before"], [])
        self.assertEqual(seen["after"], [("example-co", "Q-42", "free", None)])

    def test_opening_a_session_moves_the_store_read_place(self):
        seen = {}

        async def steps(app, pilot, pane):
            before = dict(getattr(pane.src, "marks", {}))
            await pilot.press("j")
            await settle(app, pilot, lambda: any(                                # the read place moved
                k[0] == "example-co" and v > before.get(k, 0) for k, v in getattr(pane.src, "marks", {}).items()))
            seen["marks"] = dict(getattr(pane.src, "marks", {}))
        self.run_app(steps)
        self.assertTrue(any(k[0] == "example-co" and v > 0 for k, v in seen["marks"].items()), seen["marks"])

    def test_b_sets_the_mailbox_of_a_session_registered_here(self):
        seen = {}

        async def steps(app, pilot, pane):
            await pilot.press("j")                          # GS-235: an interactive session registered here
            await settle(app, pilot)
            seen["head"] = str(app.query_one("#shift-head").render())
            await pilot.press("b")
            await settle(app, pilot)
            seen["dialog"] = type(app.screen).__name__
            if os.environ.get("SHIFT_SHOTS"):
                with open(os.path.join(os.environ["SHIFT_SHOTS"], "shift-mailbox-dialog.svg"), "w") as f:
                    f.write(app.export_screenshot())
            await pilot.click("#mail-on")
            await settle(app, pilot)
            seen["box"] = pane.src.mailbox("example-co", "ses_dddddddddddddddddddddddddd")
            seen["after"] = str(app.query_one("#shift-head").render())
        self.run_app(steps, shot="shift-mailbox.svg")
        self.assertIn("MAILBOX  On preview: you see each note first. From ghost, vector. 1 waiting.  (b)", seen["head"])
        self.assertEqual(seen["dialog"], "Mailbox")
        self.assertEqual(seen["box"]["accept"], "on")
        self.assertIn("MAILBOX  On: notes arrive between turns.", seen["after"])

    def test_b_on_a_session_from_elsewhere_says_why(self):
        seen = {}

        async def steps(app, pilot, pane):
            await pilot.press("j", "j")                     # GS-226: a fleet task
            await settle(app, pilot)
            seen["head"] = str(app.query_one("#shift-head").render())
            await pilot.press("b")
            await settle(app, pilot)
            seen["screen"] = type(app.screen).__name__
        self.run_app(steps)
        self.assertNotIn("MAILBOX", seen["head"])
        self.assertNotEqual(seen["screen"], "Mailbox")

    def test_q_queues_a_note(self):
        seen = {}

        async def steps(app, pilot, pane):
            await pilot.press("j", "j")                     # GS-226
            await settle(app, pilot)
            await pilot.press("q")
            await settle(app, pilot)
            seen["dialog"] = type(app.screen).__name__
            app.screen.query_one("#note-text").value = "The staging database was reset at noon."
            if os.environ.get("SHIFT_SHOTS"):
                with open(os.path.join(os.environ["SHIFT_SHOTS"], "shift-note-dialog.svg"), "w") as f:
                    f.write(app.export_screenshot())
            await pilot.click("#note-send")
            await settle(app, pilot)
            seen["sent"] = list(getattr(pane.src, "sent", []))
        self.run_app(steps)
        self.assertEqual(seen["dialog"], "Note")
        self.assertEqual(seen["sent"], [("example-co", "ses_bbbbbbbbbbbbbbbbbbbbbbbbbb", "note",
                                         "The staging database was reset at noon.")])

    def test_e_opens_the_proof_shelf(self):
        seen = {}

        async def steps(app, pilot, pane):
            lst = app.query_one("#shift-list", shifttab.ShiftList)
            lst.select_id("ses_ffffffffffffffffffffffffff")   # GS-214, finished, with two editions
            await settle(app, pilot)
            seen["head"] = str(app.query_one("#shift-head").render())
            await pilot.press("e")
            await settle(app, pilot)
            seen["dialog"] = type(app.screen).__name__
            seen["seal_disabled"] = app.screen.query_one("#ed-seal-0").disabled
            if os.environ.get("SHIFT_SHOTS"):
                with open(os.path.join(os.environ["SHIFT_SHOTS"], "shift-proof-shelf.svg"), "w") as f:
                    f.write(app.export_screenshot())
            await pilot.click("#ed-seal-1")                 # the draft, before a preview: the store says preview first
            await settle(app, pilot)
            seen["unsealed"] = pane.src.edition("example-co", "edn_bbbbbbbbbbbbbbbbbbbbbbbbbb")["state"]
            await pilot.press("e")
            await settle(app, pilot)
            await pilot.click("#ed-preview-1")
            await settle(app, pilot)
            await pilot.press("e")
            await settle(app, pilot)
            await pilot.click("#ed-seal-1")
            await settle(app, pilot)
            seen["sealed"] = pane.src.edition("example-co", "edn_bbbbbbbbbbbbbbbbbbbbbbbbbb")["state"]
        self.run_app(steps)
        self.assertIn("PROOF  Edition 1 · sealed · 3 items", seen["head"])
        self.assertIn("Edition 2 · draft · 1 item", seen["head"])
        self.assertEqual(seen["dialog"], "Shelf")
        self.assertTrue(seen["seal_disabled"], "a sealed edition can't be sealed again")
        self.assertEqual((seen["unsealed"], seen["sealed"]), ("draft", "sealed"))

    def test_one_key_line_steer_and_profile(self):
        """The footer's line is the design's: peek, attach, steer, queue, answer, mail, profile, next
        unseen. s opens where the session is steered; p shows its ghost; Enter attaches."""
        seen, opened = {}, []

        async def steps(app, pilot, pane):
            pane.opener = lambda place: opened.append(place["open"]) or "Opening it."
            shown = [b.description for b in pane.BINDINGS if b.show]
            seen["keys"] = shown
            await pilot.press("j", "j")                     # GS-226: control lives on GitHub
            await settle(app, pilot)
            await pilot.press("s")
            await settle(app, pilot)
            await pilot.press("p")
            await settle(app, pilot)
            seen["profile"] = type(app.screen).__name__
            seen["profile_text"] = " ".join(str(w.render()) for w in app.screen.query("Static, Label"))
            await pilot.press("escape")
            await settle(app, pilot)
        self.run_app(steps)
        self.assertEqual(seen["keys"], ["Peek", "Attach", "Steer", "Queue", "Answer", "Mail", "Profile", "Next unseen"])
        self.assertTrue(opened and opened[0].startswith("https://github.com/example-co/"), opened)
        self.assertEqual(seen["profile"], "Profile")
        self.assertIn("REDLINE", seen["profile_text"])
        self.assertIn("Coder", seen["profile_text"])

    def test_tab_order_keeps_the_old_keys(self):
        self.assertEqual(tui.LabApp.TABS.index("shift"), tui.LabApp.TABS.index("jobs") + 1)
        keys = {b.key: b.action for b in tui.LabApp.BINDINGS}
        self.assertEqual(keys["4"], "tab('doctor')")
        self.assertEqual(keys["7,S"], "tab('shift')")


class CommandTest(unittest.TestCase):
    def test_not_a_terminal_points_at_the_reader(self):
        env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "homelab", "lib"))
        p = subprocess.run([sys.executable, os.path.join(ROOT, "homelab", "bin", "bromigos-lab"), "shift"],
                           capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(p.returncode, 2)
        self.assertIn("bromigos ghosts", p.stderr)


if __name__ == "__main__":
    unittest.main()
