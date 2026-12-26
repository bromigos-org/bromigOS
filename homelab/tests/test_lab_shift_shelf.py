"""The proof shelf on the SHIFT tab (shifttab.py), driven by Textual's pilot on the example-co
fixture: `e` opens the session's editions; Preview says what the audience would see, Seal and
Revoke change the edition and the PROOF line follows; a member who is only in an edition's
audience is offered nothing the store would refuse; a button pressed after the session's re-read
failed still acts on the edition the dialog showed; and the "stored files, no edition yet" line
outlasts a refresh. The fixture's editions answer as the store's do (tests/ghosts/test_shift_shelf.py
runs both on the same editions, for an owner and for a member).

    PYTHONPATH=lib:../lib:tests python -m unittest test_lab_shift_shelf
    SHIFT_SHOTS=DIR …          also write the member's shelf as SVG into DIR
"""
import json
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

CO = "example-co"
GS214 = "ses_ffffffffffffffffffffffffff"       # finished, with edition 1 (sealed, for owners and members) and 2 (a draft)
GS226 = "ses_bbbbbbbbbbbbbbbbbbbbbbbbbb"       # a fleet task with no edition
SEALED, DRAFT = "edn_aaaaaaaaaaaaaaaaaaaaaaaaaa", "edn_bbbbbbbbbbbbbbbbbbbbbbbbbb"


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
class ShelfOnTheShiftTab(base.ShiftTabTest if base else unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with open(cls.no_requests) as f:
            d = json.load(f)
        member = json.loads(json.dumps(d))       # read by user-2, a member, who cut neither edition
        member["me"] = {"sub": "user-2", "tenants": [{"slug": CO, "role": "member"}]}
        cls.as_member = os.path.join(cls.tmp.name, "member.json")
        with open(cls.as_member, "w") as f:
            json.dump(member, f)
        files = json.loads(json.dumps(d))        # GS-226 stored a file and has no edition yet
        evs = files["tenants"][CO]["events"][GS226]
        evs.append({"seq": max(e["seq"] for e in evs) + 1, "type": "artifact.recorded", "occurred_at": "-1m",
                    "payload": {"artifact_id": "art_" + "d" * 26, "name": "demo.webm", "kind": "video", "bytes": 2048}})
        cls.with_files = os.path.join(cls.tmp.name, "files.json")
        with open(cls.with_files, "w") as f:
            json.dump(files, f)

    async def open_shelf(self, app, pilot, sid=GS214):
        app.query_one("#shift-list", shifttab.ShiftList).select_id(sid)
        await settle(app, pilot)
        await pilot.press("e")
        await settle(app, pilot)

    @staticmethod
    def buttons(app):
        return {b.id: b.disabled for b in app.screen.query("Button")}

    def test_preview_seal_revoke(self):
        seen = {}

        async def steps(app, pilot, pane):
            got = Notified(app)
            await self.open_shelf(app, pilot)
            seen["dialog"] = type(app.screen).__name__
            seen["text"] = " ".join(str(w.render()) for w in app.screen.query("Static, Label"))
            seen["buttons"] = self.buttons(app)
            seen["focus"] = app.focused.id if app.focused else None
            await pilot.click("#ed-preview-1")
            await settle(app, pilot)
            await self.open_shelf(app, pilot)
            await pilot.click("#ed-seal-1")
            await settle(app, pilot)
            seen["after_seal"] = str(app.query_one("#shift-head").render())
            await self.open_shelf(app, pilot)
            await pilot.click("#ed-revoke-0")
            await settle(app, pilot)
            seen["after_revoke"] = str(app.query_one("#shift-head").render())
            seen["states"] = [pane.src.edition(CO, e)["state"] for e in (SEALED, DRAFT)]
            seen["notes"] = got.seen
        self.run_app(steps)
        self.assertEqual(seen["dialog"], "Shelf")
        self.assertIn("GS-214 · proof shelf", seen["text"])
        self.assertIn("Captions before and after, for the co-founder", seen["text"])
        self.assertIn("For the owners, the members", seen["text"])
        self.assertIn("For 1 account (user-9)", seen["text"])
        self.assertIn(f"In BRODEC: brodec://edition/{CO}/{SEALED}", seen["text"])
        self.assertNotIn("only who cut it", seen["text"])
        self.assertEqual(seen["buttons"], {"ed-preview-0": False, "ed-seal-0": True, "ed-revoke-0": False,
                                           "ed-preview-1": False, "ed-seal-1": False, "ed-revoke-1": False,
                                           "ed-close": False})
        self.assertEqual(seen["focus"], "ed-preview-0")
        self.assertIn(("As user-9: they'd see 1 item (captions-before-after.webm) and nothing else of the company.",
                       "information"), seen["notes"])
        self.assertIn(("Sealed. It never changes now; its audience can open it.", "information"), seen["notes"])
        self.assertIn("Edition 2 · sealed · 1 item", seen["after_seal"])
        self.assertIn("Edition 1 · revoked · 3 items", seen["after_revoke"])
        self.assertEqual(seen["states"], ["revoked", "sealed"])
        self.assertFalse([n for n in seen["notes"] if n[1] == "warning"], seen["notes"])

    def test_in_the_audience_only_nothing_to_press(self):
        """user-2, a member: edition 1 is for the members, so it is on the shelf; the draft is
        nobody's but who cut it and the owners', so it isn't. No Preview, Seal or Revoke: the
        store answers each with 404 to someone who only reads the edition."""
        self.fx.shift_file = self.as_member
        seen = {}

        async def steps(app, pilot, pane):
            await self.open_shelf(app, pilot)
            seen["dialog"] = type(app.screen).__name__
            seen["text"] = " ".join(str(w.render()) for w in app.screen.query("Static, Label"))
            seen["buttons"] = self.buttons(app)
            seen["focus"] = app.focused.id if app.focused else None
            seen["tip"] = str(app.screen.query_one("#ed-revoke-0").tooltip)
            if os.environ.get("SHIFT_SHOTS"):
                with open(os.path.join(os.environ["SHIFT_SHOTS"], "shift-proof-shelf-member.svg"), "w") as f:
                    f.write(app.export_screenshot())
        self.run_app(steps)
        self.assertEqual(seen["dialog"], "Shelf")
        self.assertIn("Edition 1 · sealed · 3 items", seen["text"])
        self.assertNotIn("Edition 2", seen["text"])
        self.assertNotIn("For the owners", seen["text"])             # the audience is shown to who manages it only
        self.assertIn("only who cut it, or an owner, previews, seals or revokes it", seen["text"])
        self.assertEqual(seen["buttons"], {"ed-preview-0": True, "ed-seal-0": True, "ed-revoke-0": True,
                                           "ed-close": False})
        self.assertEqual(seen["focus"], "ed-close")
        self.assertIn("only who cut it", seen["tip"])

    def test_a_button_after_a_failed_read_acts_on_the_dialogs_edition(self):
        """The session's re-read fails while the shelf is open (the pane says "Can't read this
        session" and holds no session): Seal still seals the edition the dialog showed."""
        seen = {}

        async def steps(app, pilot, pane):
            got = Notified(app)
            pane.src.preview_edition(CO, DRAFT, "user-9")
            await self.open_shelf(app, pilot)
            pane._show_session(GS214, None, [], 0, "the store didn't answer")     # what a failed re-read does
            seen["current"] = pane.current
            await pilot.click("#ed-seal-1")
            await settle(app, pilot)
            seen["state"] = pane.src.edition(CO, DRAFT)["state"]
            seen["notes"] = got.seen
        self.run_app(steps)
        self.assertIsNone(seen["current"])
        self.assertEqual(seen["state"], "sealed")
        self.assertIn(("Sealed. It never changes now; its audience can open it.", "information"), seen["notes"])

    def test_stored_files_line_outlasts_a_refresh(self):
        self.fx.shift_file = self.with_files
        seen = {}

        async def steps(app, pilot, pane):
            got = Notified(app)
            app.query_one("#shift-list", shifttab.ShiftList).select_id(GS226)
            await settle(app, pilot)
            seen["first"] = str(app.query_one("#shift-head").render())
            await pilot.press("r")                                  # the store is read again: no new event
            await settle(app, pilot)
            seen["again"] = str(app.query_one("#shift-head").render())
            await pilot.press("e")
            await settle(app, pilot)
            seen["notes"] = got.seen
        self.run_app(steps)
        line = "PROOF  stored files, no edition yet: bromigos ghosts edition new GS-226"
        self.assertIn(line, seen["first"])
        self.assertIn(line, seen["again"])
        self.assertIn(("No edition of this session yet. Cut one with bromigos ghosts edition new GS-226.", "warning"),
                      seen["notes"])


# the harness's own tests run in test_lab_shift.py; here only the shelf's
for _name in [n for n in vars(base.ShiftTabTest) if n.startswith("test_")] if base else []:
    setattr(ShelfOnTheShiftTab, _name, None)


if __name__ == "__main__":
    unittest.main()
