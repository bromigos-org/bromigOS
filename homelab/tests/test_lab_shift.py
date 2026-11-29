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

    @classmethod
    def tearDownClass(cls):
        cls._theme.stop()

    def setUp(self):
        self.state = tempfile.TemporaryDirectory()
        self.seen = S.Seen(os.path.join(self.state.name, "shift.json"))
        self.fx.shift_error = None
        self.fx.shift_file = FIXTURE
        self.opened = []

    def tearDown(self):
        self.state.cleanup()

    def run_app(self, steps, size=(150, 46), shot=None):
        app = tui.LabApp(source=self.fx, interval=3600, initial="shift", shift_seen=self.seen)

        async def go():
            async with app.run_test(size=size) as pilot:
                pane = app.query_one("#shiftpane", shifttab.ShiftPane)
                pane.opener = lambda place, _app: self.opened.append(place["open"]) or ""
                await pilot.pause(0.8)
                await steps(app, pilot, pane)
                if shot and os.environ.get("SHIFT_SHOTS"):
                    with open(os.path.join(os.environ["SHIFT_SHOTS"], shot), "w") as f:
                        f.write(app.export_screenshot())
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
            await pilot.pause(0.5)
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

    def test_raw_stream_and_back(self):
        seen = {}

        async def steps(app, pilot, pane):
            await pilot.press("tab")
            await pilot.pause(0.2)
            seen["raw"] = "\n".join(str(x) for x in app.query_one("#shift-log").lines)
            await pilot.press("tab")
            await pilot.pause(0.2)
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
            await pilot.pause(0.4)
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
            await pilot.press("j", "j", "enter")
            await pilot.pause(0.5)
            seen["left_after"] = app.query_one("#shift-left").region.width
            seen["head"] = str(app.query_one("#shift-head").render())
            await pilot.press("escape")
            await pilot.pause(0.2)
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
            await pilot.pause(0.4)
            await pilot.press("a")
            await pilot.pause(0.2)
            self.assertIsInstance(app.screen, shifttab.Attach)
            await pilot.press("enter")
            await pilot.pause(0.2)
            await pilot.press("k")                          # GS-235: one place, a Herdr pane
            await pilot.pause(0.4)
            await pilot.press("a")
            await pilot.pause(0.2)
        self.run_app(steps)
        self.assertEqual(self.opened[0], "https://github.com/example-co/app/issues/211")
        self.assertEqual(self.opened[1], "herdr:pane/3")

    def test_filter(self):
        seen = {}

        async def steps(app, pilot, pane):
            await pilot.press("slash")
            await pilot.pause(0.1)
            await pilot.press(*"signup", "enter")
            await pilot.pause(0.2)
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
        with open(FIXTURE) as f:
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
