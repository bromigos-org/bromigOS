"""Session notes on the SHIFT tab (shifttab.py), driven by Textual's pilot on the example-co
fixture: the note dialog (`q`) sends to the session it was opened on, a refused note says so, a
queued one shows in the session's MAILBOX line, and the mailbox dialog (`b`) keeps its session
too. The fixture's send_note refuses what the store path refuses (tests/ghosts/test_shift_notes.py
runs both on the same inputs).

    PYTHONPATH=lib:../lib:tests python -m unittest test_lab_shift_notes
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import isolated_home  # noqa: E402,F401  (a home of its own, before bromigos_homelab reads one)

try:
    import textual  # noqa: F401
    from bromigos_homelab import shifttab
    import test_lab_shift as base           # its run_app; imported as a module, so its own tests aren't collected here
    from test_lab_tui import settle
except ImportError:
    textual = None
    base = None

GS226 = "ses_bbbbbbbbbbbbbbbbbbbbbbbbbb"       # a fleet task, not registered here
GS235 = "ses_dddddddddddddddddddddddddd"       # registered here; its mailbox takes ghost and vector, not people
TEXT = "The staging database was reset at noon."


class Notified:
    """Every notice the app shows, in order."""

    def __init__(self, app):
        self.seen = []
        real = app.notify

        def notify(message, *a, **kw):
            self.seen.append((str(message), kw.get("severity", "information")))
            return real(message, *a, **kw)
        app.notify = notify


@unittest.skipIf(textual is None, "python-textual isn't installed")
class NotesOnTheShiftTab(base.ShiftTabTest if base else unittest.TestCase):
    async def open_note(self, app, pilot, sid):
        app.query_one("#shift-list", shifttab.ShiftList).select_id(sid)
        await settle(app, pilot)
        await pilot.press("q")
        await settle(app, pilot)

    def test_the_note_goes_to_the_session_the_dialog_named_after_a_failed_read(self):
        """A read of the session that fails while the dialog is open (the pane says "Can't read
        this session") leaves no session under the cursor: the note still goes to GS-226."""
        seen = {}

        async def steps(app, pilot, pane):
            got = Notified(app)
            await self.open_note(app, pilot, GS226)
            seen["title"] = str(app.screen.query_one(".title").render())
            pane._show_session(GS226, None, [], 0, "the store didn't answer")     # what a failed re-read does
            seen["current"] = pane.current
            app.screen.query_one("#note-text").value = TEXT
            await pilot.click("#note-send")
            await settle(app, pilot)
            seen["sent"] = list(getattr(pane.src, "sent", []))
            seen["notes"] = got.seen
        self.run_app(steps)
        self.assertEqual(seen["title"], "A note for GS-226")
        self.assertIsNone(seen["current"])
        self.assertEqual(seen["sent"], [("example-co", GS226, "note", TEXT)])
        self.assertIn(("Sent. It waits in the session's mailbox and reaches it at the start of its next turn, if its "
                       "mailbox takes notes.", "information"), seen["notes"])

    def test_the_note_goes_to_the_session_the_dialog_named_after_the_list_moved_on(self):
        seen = {}

        async def steps(app, pilot, pane):
            await self.open_note(app, pilot, GS226)
            pane.current = dict(pane.src.session("example-co", GS235))           # another session read in meanwhile
            app.screen.query_one("#note-text").value = TEXT
            await pilot.press("enter")
            await settle(app, pilot)
            seen["sent"] = list(getattr(pane.src, "sent", []))
        self.run_app(steps)
        self.assertEqual(seen["sent"], [("example-co", GS226, "note", TEXT)])

    def test_a_note_its_mailbox_refuses_is_a_warning(self):
        seen = {}

        async def steps(app, pilot, pane):
            got = Notified(app)
            await self.open_note(app, pilot, GS235)
            app.screen.query_one("#note-text").value = TEXT
            await pilot.click("#note-send")
            await settle(app, pilot)
            seen["notes"] = got.seen
            seen["head"] = str(app.query_one("#shift-head").render())
        self.run_app(steps)
        self.assertIn(("Sent. The session's mailbox doesn't take notes from people: it was recorded and won't be "
                       "delivered.", "warning"), seen["notes"])
        self.assertIn("From ghost, vector. 1 waiting.", seen["head"])

    def test_a_queued_note_shows_as_waiting_in_the_mailbox_line(self):
        seen = {}

        async def steps(app, pilot, pane):
            pane.src.set_mailbox("example-co", GS235, "on", ["ghost", "vector", "person"])
            await self.open_note(app, pilot, GS235)
            seen["before"] = str(app.query_one("#shift-head").render())
            app.screen.query_one("#note-text").value = TEXT
            await pilot.click("#note-send")
            await settle(app, pilot, lambda: "2 waiting" in str(app.query_one("#shift-head").render()))
            seen["after"] = str(app.query_one("#shift-head").render())
        self.run_app(steps)
        self.assertIn("MAILBOX  On: notes arrive between turns. From ghost, vector, person. 1 waiting.", seen["before"])
        self.assertIn("MAILBOX  On: notes arrive between turns. From ghost, vector, person. 2 waiting.", seen["after"])

    def test_an_empty_note_is_not_sent(self):
        seen = {}

        async def steps(app, pilot, pane):
            await self.open_note(app, pilot, GS226)
            app.screen.query_one("#note-text").value = "   "
            await pilot.press("enter")
            await settle(app, pilot)
            seen["dialog"] = type(app.screen).__name__
            seen["sent"] = list(getattr(pane.src, "sent", []))
        self.run_app(steps)
        self.assertEqual((seen["dialog"], seen["sent"]), ("Note", []))

    def test_the_mailbox_dialog_keeps_its_session(self):
        seen = {}

        async def steps(app, pilot, pane):
            app.query_one("#shift-list", shifttab.ShiftList).select_id(GS235)
            await settle(app, pilot)
            await pilot.press("b")
            await settle(app, pilot)
            seen["dialog"] = type(app.screen).__name__
            pane._show_session(GS235, None, [], 0, "the store didn't answer")
            await pilot.click("#mail-on")
            await settle(app, pilot)
            seen["box"] = pane.src.mailbox("example-co", GS235)
        self.run_app(steps)
        self.assertEqual(seen["dialog"], "Mailbox")
        self.assertEqual(seen["box"]["accept"], "on")


# the harness's own tests run in test_lab_shift.py; here only the notes'
for _name in [n for n in vars(base.ShiftTabTest) if n.startswith("test_")] if base else []:
    setattr(NotesOnTheShiftTab, _name, None)


if __name__ == "__main__":
    unittest.main()
